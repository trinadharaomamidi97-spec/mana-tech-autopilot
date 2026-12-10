#!/usr/bin/env python3
"""Create one daily 40-second Telugu Reel using local male TTS and Wikimedia Commons media."""
from __future__ import annotations
import argparse, datetime as dt, html, json, os, re, subprocess, sys, tempfile, time, wave
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo
import requests
import numpy as np
from huggingface_hub import snapshot_download

OUT=Path(os.getenv("OUTPUT_DIR","output"))
HERE=Path(__file__).resolve().parent
TTS_MODEL_ID=os.getenv("TTS_MODEL_ID","sulabhkatiyar/indic-tiny-tts-telugu")
TTS_VOICE="male"
API="https://commons.wikimedia.org/w/api.php"
SESSION=requests.Session()
SESSION.headers.update({"User-Agent":"ManaTechTeluguDailyReel/1.0 (educational video generator)"})

def clean(value: Any)->str:
    if isinstance(value,dict): value=value.get("value","")
    return re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",str(value)))).strip()

def four_scene_story(story:dict[str,Any])->dict[str,Any]:
    """Keep hook, explanation and payoff in four 10-second scenes."""
    result=dict(story)
    scenes=story.get("scenes",[])
    if len(scenes)>=5:
        result["scenes"]=[scenes[0],scenes[1],scenes[2],scenes[-1]]
    elif len(scenes)==4:
        result["scenes"]=scenes
    else:
        raise RuntimeError("Prepared story must contain at least four scenes")
    return result

def daily_story(topic: str|None=None)->dict[str,Any]:
    bank=json.loads((HERE/"script_bank.json").read_text(encoding="utf-8"))
    stories=bank["stories"]
    if topic:
        found=next((s for s in stories if topic.lower() in (s["id"]+" "+s["title"]).lower()),None)
        if found: return four_scene_story(found)
    today=dt.datetime.now(ZoneInfo("Asia/Kolkata")).date()
    return four_scene_story(stories[(today-dt.date(2025,1,1)).days % len(stories)])

def load_tts():
    folder=snapshot_download(repo_id=TTS_MODEL_ID,ignore_patterns=["*.safetensors"])
    sys.path.insert(0,folder)
    from indic_tiny_tts import TinyTTSOnnx
    return TinyTTSOnnx.from_pretrained(folder)

def make_audio(tts:Any,text:str,path:Path)->float:
    tts.save_wav(tts.synthesize(text,voice=TTS_VOICE),str(path))
    with wave.open(str(path),"rb") as w: seconds=w.getnframes()/float(w.getframerate())
    if seconds<=0 or seconds>9.85: raise RuntimeError(f"Telugu narration duration {seconds:.1f}s does not fit its 8-second scene")
    return seconds

def _words(value:str)->set[str]:
    return {w.lower() for w in re.findall(r"[a-zA-Z0-9]+", value) if len(w)>2}

def commons_asset(query:str,story_topic:str)->dict[str,Any]:
    """Search Commons with progressively broader topic terms; never accept unrelated media."""
    qwords=_words(query); twords=_words(story_topic)
    search_terms=[]
    for term in (query, " ".join(sorted(qwords)), story_topic, " ".join(sorted(twords))):
        term=term.strip()
        if term and term.lower() not in [x.lower() for x in search_terms]:
            search_terms.append(term)
    # Query broadly and classify by actual MIME type. Commons search does not
    # consistently honour filetype filters for every generator/search combination.
    for kind in ("video","image"):
        found={}
        for term in search_terms:
            params={"action":"query","format":"json","generator":"search","gsrsearch":term,
                    "gsrnamespace":6,"gsrlimit":50,"prop":"imageinfo",
                    "iiprop":"url|extmetadata|size|mime","iiurlwidth":1920}
            r=SESSION.get(API,params=params,timeout=45)
            if r.status_code==429:
                time.sleep(5); r=SESSION.get(API,params=params,timeout=45)
            r.raise_for_status()
            for page in r.json().get("query",{}).get("pages",{}).values():
                info=(page.get("imageinfo") or [{}])[0]
                mime=info.get("mime",""); width,height=int(info.get("width",0)),int(info.get("height",0))
                if kind=="video":
                    url=info.get("url","")
                    if not mime.startswith("video/") or not url.lower().split("?")[0].endswith((".mp4",".webm",".ogv",".ogg",".mov")): continue
                else:
                    if not mime.startswith("image/") or not ((width>=3840 and height>=2160) or (height>=3840 and width>=2160)): continue
                    url=info.get("url")
                    if not url: continue
                meta=info.get("extmetadata",{}); title=page.get("title","")
                title_words=_words(title+" "+clean(meta.get("ImageDescription","")))
                qhits=len(qwords & title_words); thits=len(twords & title_words)
                # At least one concrete scene or story-topic term must match.
                if qhits<1 and thits<1: continue
                page_url="https://commons.wikimedia.org/wiki/"+requests.utils.quote(title.replace(" ","_"),safe=":_")
                found[title]={"title":title,"url":url,"page_url":page_url,
                    "media_type":kind,"mime":mime,"width":width,"height":height,
                    "artist":clean(meta.get("Artist")),"credit":clean(meta.get("Credit")),
                    "license":clean(meta.get("LicenseShortName")),"license_url":clean(meta.get("LicenseUrl")),
                    "source":"Wikimedia Commons","matched_query_terms":sorted(qwords & title_words),
                    "matched_topic_terms":sorted(twords & title_words),"search_term":term}
        if found:
            results=list(found.values())
            results.sort(key=lambda x:(len(x["matched_query_terms"])*3+len(x["matched_topic_terms"])*4,
                                       x["width"]*x["height"]),reverse=True)
            print(f"Matched {kind} using Commons query: {results[0]['search_term']}")
            return results[0]
    raise RuntimeError(f"No topic-matched Commons video or image for scene '{query}' in story '{story_topic}'. Refusing unrelated footage.")

def download(asset:dict[str,Any],path:Path)->None:
    with SESSION.get(asset["url"],stream=True,timeout=(30,120)) as r:
        r.raise_for_status()
        with path.open("wb") as f:
            for chunk in r.iter_content(1024*1024):
                if chunk: f.write(chunk)
    if path.stat().st_size<20000: raise RuntimeError("Commons media download was unexpectedly small")

def ffmpeg(args:list[str])->None:
    subprocess.run(args,check=True)

def visual_clip(asset:dict[str,Any],dest:Path,work:Path,index:int)->None:
    src=work/f"source_{index:02d}{'.mp4' if asset['media_type']=='video' else '.img'}"
    download(asset,src)
    if asset["media_type"]=="video":
        ffmpeg(["ffmpeg","-y","-stream_loop","-1","-i",str(src),"-t","10","-an","-vf",
          "scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,fps=30,eq=saturation=1.22:contrast=1.06,setsar=1",
          "-c:v","libx264","-preset","veryfast","-crf","19","-pix_fmt","yuv420p",str(dest)])
    else:
        ffmpeg(["ffmpeg","-y","-loop","1","-framerate","30","-i",str(src),"-t","10","-vf",
          "scale=2400:4267:force_original_aspect_ratio=increase,crop=2400:4267,"
          "zoompan=z='min(zoom+0.0007,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=300:s=2160x3840:fps=30,eq=saturation=1.22:contrast=1.06,setsar=1",
          "-an","-c:v","libx264","-preset","veryfast","-crf","21","-pix_fmt","yuv420p",str(dest)])

def make_music(path:Path)->None:
    """Create an original quiet ambient music bed locally."""
    rate=48000; seconds=40
    t=np.arange(rate*seconds,dtype=np.float32)/rate
    audio=np.zeros_like(t)
    chords=[(130.81,164.81,196.00),(110.00,146.83,174.61),(98.00,123.47,146.83),(116.54,146.83,174.61)]
    for i,chord in enumerate(chords):
        mask=(t>=i*10)&(t<(i+1)*10); local=t[mask]-i*10
        swell=np.minimum(1.0,local/1.8)*np.minimum(1.0,(10-local)/1.8)
        pad=sum(np.sin(2*np.pi*hz*local) for hz in chord)
        audio[mask]+=0.090*swell*pad
    fade=np.minimum(1.0,t/1.5)*np.minimum(1.0,(seconds-t)/2.0)
    pcm=(np.clip(audio*fade,-0.8,0.8)*32767).astype("<i2")
    with wave.open(str(path),"wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(np.column_stack((pcm,pcm)).ravel().tobytes())

def wrap_telugu(text:str,max_chars:int=27)->str:
    words=text.split(); rows=[]; current=""
    for word in words:
        candidate=(current+" "+word).strip()
        if current and len(candidate)>max_chars:
            rows.append(current); current=word
        else: current=candidate
    if current: rows.append(current)
    return "\n".join(rows[:3])

def render(clips:list[Path],audios:list[Path],srt:Path,out:Path,work:Path,music:Path)->None:
    segments=[]
    for i,(clip,audio) in enumerate(zip(clips,audios)):
        seg=work/f"segment_{i:02d}.mp4"
        ffmpeg(["ffmpeg","-y","-i",str(clip),"-i",str(audio),"-filter_complex",
          "[1:a]apad=pad_dur=10,atrim=duration=10,loudnorm=I=-16:TP=-1.5:LRA=11[a]",
          "-map","0:v:0","-map","[a]","-t","10","-c:v","copy","-c:a","aac","-b:a","160k","-ar","48000",
          "-movflags","+faststart",str(seg)])
        segments.append(seg)
    concat=work/"concat.txt"
    concat.write_text("".join(f"file '{p.as_posix()}'\n" for p in segments),encoding="utf-8")
    sub=srt.as_posix().replace(":",r"\:")
    vf=f"subtitles=filename='{sub}':force_style='FontName=Noto Sans Telugu,FontSize=58,Outline=2,Shadow=1,BorderStyle=3,BackColour=&H80000000,Alignment=2,MarginV=520,MarginL=180,MarginR=180,WrapStyle=2'"
    ffmpeg(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),"-i",str(music),
      "-filter_complex","[0:a]loudnorm=I=-16:TP=-1.5:LRA=11[voice];[1:a]volume=0.16,afade=t=in:st=0:d=1.5,afade=t=out:st=37:d=3[bg];[voice][bg]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.95[mix]",
      "-vf",vf,"-map","0:v:0","-map","[mix]","-t","40","-c:v","libx264","-preset","veryfast","-crf","21","-pix_fmt","yuv420p",
      "-c:a","aac","-b:a","160k","-ar","48000","-movflags","+faststart",str(out)])

def validate(path:Path)->None:
    r=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(path)],
      check=True,capture_output=True,text=True)
    duration=float(r.stdout.strip())
    if abs(duration-40)>0.35: raise RuntimeError(f"Output is {duration:.2f}s, expected 40s")

def main()->None:
    p=argparse.ArgumentParser()
    p.add_argument("--topic",default=None,help="Optional prepared story ID/title; scheduled runs choose automatically")
    args=p.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    story=daily_story(args.topic)
    if len(story.get("scenes",[]))!=4: raise RuntimeError("Story must contain exactly five scenes")
    print("Selected:",story["title"])
    with tempfile.TemporaryDirectory(prefix="telugu-reel-") as td:
        work=Path(td); print("Loading local male Telugu TTS:",TTS_MODEL_ID); tts=load_tts()
        clips=[]; audios=[]; assets=[]
        for i,(line,query) in enumerate(story["scenes"],1):
            print(f"Scene {i}/5: {query}")
            asset=commons_asset(query,story["topic"]); clip=work/f"scene_{i:02d}.mp4"; visual_clip(asset,clip,work,i)
            audio=work/f"narration_{i:02d}.wav"; duration=make_audio(tts,line,audio)
            clips.append(clip); audios.append(audio); assets.append(asset)
            print(f"Voice duration: {duration:.2f}s")
        lines=[]
        for i,(line,_) in enumerate(story["scenes"]):
            start=i*10; lines.extend([str(i+1),f"00:00:{start:02d},000 --> 00:00:{start+10:02d},000",wrap_telugu(line),""])
        srt=OUT/"subtitles.srt"; srt.write_text("\n".join(lines),encoding="utf-8")
        music=work/"original_ambient_music.wav"; make_music(music)
        output=OUT/"mana-tech-telugu-reel.mp4"; render(clips,audios,srt,output,work,music); validate(output)
        narration=" ".join(scene[0] for scene in story["scenes"])
        manifest={"story_id":story["id"],"topic":story["topic"],"title":story["title"],"hook":story["hook"],
          "generated_date_ist":dt.datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),"duration_seconds":40,
          "format":"2160x3840","fps":30,"audio_voice":"male","background_music":"original locally synthesized ambient instrumental mixed at clearly audible level under narration","tts_model":TTS_MODEL_ID,
          "tts_model_license":"CC-BY-4.0","tts_attribution":"Indic Tiny TTS Telugu by Sulabh Katiyar; AI4Bharat Rasa dataset. https://huggingface.co/sulabhkatiyar/indic-tiny-tts-telugu",
          "narration":narration,"source_urls":story["source_urls"],
          "fact_check_note":"Prepared script with source links; review claims before publication.","media_policy":"Only scene-query or story-topic matched Commons assets are accepted; unrelated fallback is disabled.","subtitle_style":"Wrapped Telugu captions with safe bottom margin and dark translucent background.","music_note":"Original instrumental generated locally; mixed at a clearly audible level beneath narration; no third-party music track.",
          "scenes":[{"seconds":10,"narration":line,"visual_query":query,"footage":asset}
                    for (line,query),asset in zip(story["scenes"],assets)]}
        (OUT/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
        credits="\n".join(f"- {a['title']} — {a['artist'] or a['credit'] or 'Creator not stated'}; {a['license'] or 'See file page'}; {a['page_url']}" for a in assets)
        (OUT/"caption.txt").write_text(story["title"]+"\n\n"+story["hook"]+"\n\n"+narration+
          "\n\nFootage credits:\n"+credits+"\n\nTelugu male voice: Indic Tiny TTS Telugu; AI4Bharat Rasa dataset. https://huggingface.co/sulabhkatiyar/indic-tiny-tts-telugu",
          encoding="utf-8")
        print("Created",output)

if __name__=="__main__": main()
