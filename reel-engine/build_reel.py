#!/usr/bin/env python3
"""Build a 40-second Telugu narrated vertical Reel from licensed stock footage."""
from __future__ import annotations
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import requests
from google.cloud import texttospeech

OUT = Path(os.getenv("OUTPUT_DIR", "output"))
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")


def required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required GitHub secret/environment variable: {name}")
    return value


def make_story(topic: str) -> dict[str, Any]:
    key = required_env("GEMINI_API_KEY")
    prompt = f"""
Create a factual 40-second Telugu (India) documentary-style short Reel about: {topic!r}.
Return ONLY JSON with this shape:
{{"title":"Telugu title","hook":"short Telugu hook","scenes":[{{"seconds":8,"narration":"natural spoken Telugu, 1-2 sentences","visual_query":"2-5 English words describing the exact footage","fact_note":"brief factual basis","source_urls":["https://credible-source.example/page"]}}]}}
Exactly five scenes, each exactly 8 seconds. Keep the complete narration concise enough for 40 seconds at a clear moderate pace (about 65-75 Telugu words total). Do not invent statistics or sensational claims. Use web search to ground factual statements and include at least one credible evidence URL per scene. Omit any claim you cannot verify. Each visual query must depict its narration literally and specifically. Use natural conversational Telugu, not English transliteration.
"""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    response = requests.post(
        url,
        params={"key": key},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "tools": [{"google_search": {}}],
            "generationConfig": {"temperature": 0.25},
        },
        timeout=120,
    )
    response.raise_for_status()
    raw = response.json()["candidates"][0]["content"]["parts"][0]["text"]
    story = json.loads(raw[raw.find("{"):raw.rfind("}") + 1])
    scenes = story.get("scenes", [])
    if len(scenes) != 5:
        raise RuntimeError("AI did not return exactly five scenes")
    for scene in scenes:
        if int(scene.get("seconds", 0)) != 8 or not scene.get("narration") or not scene.get("visual_query"):
            raise RuntimeError("AI returned an incomplete 8-second scene")
        urls = scene.get("source_urls", [])
        if not urls or not all(isinstance(u, str) and u.startswith("https://") for u in urls):
            raise RuntimeError("A scene is missing credible evidence URLs")
    return story


def pixabay_video(query: str, api_key: str) -> dict[str, Any]:
    response = requests.get(
        "https://pixabay.com/api/videos/",
        params={"key": api_key, "q": query, "safesearch": "true", "per_page": 15, "video_type": "film"},
        timeout=45,
    )
    response.raise_for_status()
    hits = response.json().get("hits", [])
    hits = [
        h for h in hits
        if h.get("videos") and any(
            v.get("width", 0) >= 960 and v.get("height", 0) >= 540
            for v in h["videos"].values()
        )
    ]
    if not hits:
        raise RuntimeError(f"No suitable Pixabay footage for scene query: {query}")
    hits.sort(key=lambda h: (h.get("downloads", 0), h.get("likes", 0)), reverse=True)
    hit = hits[0]
    variants = sorted(
        hit["videos"].values(),
        key=lambda v: v.get("width", 0) * v.get("height", 0),
        reverse=True,
    )
    video = next(
        (v for v in variants if v.get("width", 0) >= 960 and v.get("height", 0) >= 540),
        variants[0],
    )
    return {
        "url": video["url"],
        "pageURL": hit.get("pageURL", ""),
        "id": hit.get("id"),
        "creator": hit.get("user", ""),
        "tags": hit.get("tags", ""),
        "width": video.get("width"),
        "height": video.get("height"),
        "duration": hit.get("duration"),
        "source": "Pixabay Content License",
        "license_url": "https://pixabay.com/service/license/",
    }


def nasa_video_candidates(query: str) -> list[dict[str, str]]:
    """Discovery only: NASA assets need individual rights review before use."""
    response = requests.get(
        "https://images-api.nasa.gov/search",
        params={"q": query, "media_type": "video", "page_size": 8},
        timeout=45,
    )
    response.raise_for_status()
    found = []
    for item in response.json().get("collection", {}).get("items", []):
        data = (item.get("data") or [{}])[0]
        if data.get("media_type") == "video" and data.get("nasa_id"):
            found.append({
                "nasa_id": data["nasa_id"],
                "title": data.get("title", ""),
                "center": data.get("center", ""),
                "description": data.get("description", "")[:1000],
                "review_required": "true",
                "guidelines": "https://www.nasa.gov/nasa-brand-center/images-and-media/",
            })
    return found


def download_clip(asset: dict[str, Any], destination: Path) -> None:
    with requests.get(asset["url"], stream=True, timeout=90) as response:
        response.raise_for_status()
        with destination.open("wb") as handle:
            for chunk in response.iter_content(1024 * 1024):
                if chunk:
                    handle.write(chunk)
    if destination.stat().st_size < 100_000:
        raise RuntimeError(f"Downloaded footage is unexpectedly small: {destination.name}")


def synthesize_telugu(text: str, destination: Path) -> None:
    client = texttospeech.TextToSpeechClient()
    voice = texttospeech.VoiceSelectionParams(
        language_code="te-IN",
        name=os.getenv("TTS_VOICE_NAME", "te-IN-Standard-B"),
    )
    audio_config = texttospeech.AudioConfig(
        audio_encoding=texttospeech.AudioEncoding.MP3,
        speaking_rate=0.96,
        pitch=-1.0,
    )
    result = client.synthesize_speech(
        input=texttospeech.SynthesisInput(text=text),
        voice=voice,
        audio_config=audio_config,
    )
    destination.write_bytes(result.audio_content)


def run_ffmpeg(command: list[str]) -> None:
    subprocess.run(command, check=True)


def render(clips: list[Path], narration: Path, output: Path, work: Path) -> None:
    shots = []
    for index, clip in enumerate(clips):
        shot = work / f"shot_{index:02d}.mp4"
        run_ffmpeg([
            "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(clip), "-t", "8", "-an",
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,setsar=1",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(shot),
        ])
        shots.append(shot)
    concat_file = work / "concat.txt"
    concat_file.write_text(
        "".join(f"file '{shot.as_posix()}'\n" for shot in shots),
        encoding="utf-8",
    )
    silent_video = work / "video.mp4"
    run_ffmpeg([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-t", "40", "-c", "copy", str(silent_video),
    ])
    run_ffmpeg([
        "ffmpeg", "-y", "-i", str(silent_video), "-i", str(narration), "-t", "40",
        "-map", "0:v:0", "-map", "1:a:0", "-vf", "format=yuv420p",
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,apad=pad_dur=40",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-shortest", "-movflags", "+faststart", str(output),
    ])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--topic", required=True)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="telugu-reel-") as temp_dir:
        work = Path(temp_dir)
        story = make_story(args.topic)
        pixabay_key = required_env("PIXABAY_API_KEY")
        clip_paths: list[Path] = []
        footage = []
        nasa_candidates = []
        for index, scene in enumerate(story["scenes"], start=1):
            print(f"Finding footage for scene {index}/5: {scene['visual_query']}")
            asset = pixabay_video(scene["visual_query"], pixabay_key)
            clip_path = work / f"scene_{index:02d}.mp4"
            download_clip(asset, clip_path)
            clip_paths.append(clip_path)
            footage.append(asset)
            # NASA results are attached as review-only alternatives, never auto-inserted.
            nasa_candidates.append(nasa_video_candidates(scene["visual_query"]))
        narration_text = " ".join(scene["narration"].strip() for scene in story["scenes"])
        narration_path = work / "narration.mp3"
        synthesize_telugu(narration_text, narration_path)
        output = OUT / "mana-tech-telugu-reel.mp4"
        render(clip_paths, narration_path, output, work)

        srt_lines = []
        for index, scene in enumerate(story["scenes"]):
            start, end = index * 8, index * 8 + 8
            srt_lines.extend([
                str(index + 1),
                f"00:00:{start:02d},000 --> 00:00:{end:02d},000",
                scene["narration"],
                "",
            ])
        (OUT / "subtitles.srt").write_text("\n".join(srt_lines), encoding="utf-8")

        manifest = {
            "topic": args.topic,
            "title": story.get("title"),
            "hook": story.get("hook"),
            "duration_seconds": 40,
            "format": "1080x1920",
            "fps": 30,
            "audio_voice": os.getenv("TTS_VOICE_NAME", "te-IN-Standard-B"),
            "narration": narration_text,
            "nasa_review_candidates": nasa_candidates,
            "nasa_clearance_note": "NASA candidates are not used in the rendered MP4. Verify each item's rights and third-party credits manually before any use.",
            "scenes": [
                {
                    "seconds": scene["seconds"],
                    "narration": scene["narration"],
                    "visual_query": scene["visual_query"],
                    "fact_note": scene.get("fact_note"),
                    "source_urls": scene["source_urls"],
                    "footage": asset,
                }
                for scene, asset in zip(story["scenes"], footage)
            ],
        }
        (OUT / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (OUT / "caption.txt").write_text(
            story.get("title", args.topic) + "\n\n" + narration_text,
            encoding="utf-8",
        )
        print(f"Created {output}")


if __name__ == "__main__":
    main()
