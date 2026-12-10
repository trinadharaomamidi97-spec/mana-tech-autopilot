#!/usr/bin/env python3
"""Publish the existing daily Instagram Feed assets to a Facebook Page.

This is an independent publisher. It reads posts/YYYY-MM-DD.json but stores
Facebook state under facebook/YYYY-MM-DD.json; it never edits Instagram code
or the Instagram post manifest.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
API_VERSION = os.getenv("META_API_VERSION", "v27.0")
API_BASE = f"https://graph.facebook.com/{API_VERSION}"
IMAGE_PREFIX = (
    "https://raw.githubusercontent.com/"
    "trinadharaomamidi97-spec/mana-tech-autopilot/main/"
)
CAPTION_LIMIT = 2200


class FacebookAPIError(RuntimeError):
    pass


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def graph_post(edge: str, params: dict[str, str], token: str) -> dict:
    request = Request(
        f"{API_BASE}/{edge.lstrip('/')}",
        data=urlencode(params).encode("utf-8"),
        headers={
            "User-Agent": "ManaTechTeluguFacebookPublisher/1.0",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=60) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            raise FacebookAPIError(f"Meta returned HTTP {exc.code}.") from None
    except URLError as exc:
        raise FacebookAPIError(f"Network error contacting Meta: {exc.reason}") from None
    except TimeoutError:
        raise FacebookAPIError("Timed out contacting Meta.") from None

    if isinstance(payload, dict) and payload.get("error"):
        error = payload["error"]
        code = error.get("code", "unknown")
        message = error.get("message", "Unknown Graph API error")
        raise FacebookAPIError(f"Meta Graph API error {code}: {message}")
    if not isinstance(payload, dict):
        raise FacebookAPIError("Meta returned an unexpected response.")
    return payload


def caption_for(post: dict) -> str:
    parts = [
        str(post.get("title", "")).strip(),
        str(post.get("description", "")).strip(),
        str(post.get("call_to_action", "")).strip(),
    ]
    hashtags = post.get("hashtags", [])
    if not isinstance(hashtags, list) or any(not isinstance(x, str) for x in hashtags):
        raise ValueError(f"Invalid hashtags for post {post.get('id')}.")
    tags = [x.strip() for x in hashtags if x.strip()]
    if any(not re.fullmatch(r"#[\w]+", x, flags=re.UNICODE) for x in tags):
        raise ValueError(f"Invalid hashtag format for post {post.get('id')}.")
    if tags:
        parts.append(" ".join(tags))
    caption = "\n\n".join(x for x in parts if x)
    if not caption or len(caption) > CAPTION_LIMIT:
        raise ValueError(f"Facebook caption for {post.get('id')} is empty or exceeds {CAPTION_LIMIT} characters.")
    return caption


def image_urls_for(post: dict) -> list[str]:
    urls = post.get("image_urls")
    if urls is None:
        urls = [post.get("image_url", "")]
    if not isinstance(urls, list) or not 1 <= len(urls) <= 10:
        raise ValueError(f"Post {post.get('id')} must have 1–10 image URLs.")
    cleaned = [str(url).strip() for url in urls]
    if any(not url.startswith(IMAGE_PREFIX) for url in cleaned):
        raise ValueError(f"Post {post.get('id')} contains an image URL outside the approved repository.")
    return cleaned


def commit_state(path: Path, state: dict, message: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    relative = path.relative_to(ROOT).as_posix()
    subprocess.run(["git", "config", "user.name", "github-actions[bot]"], cwd=ROOT, check=True)
    subprocess.run(
        ["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"],
        cwd=ROOT, check=True,
    )
    subprocess.run(["git", "add", relative], cwd=ROOT, check=True)
    diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT, check=False)
    if diff.returncode == 0:
        return
    if diff.returncode != 1:
        raise RuntimeError("Could not inspect staged Facebook state changes.")
    subprocess.run(["git", "commit", "-m", message], cwd=ROOT, check=True)
    subprocess.run(["git", "push", "origin", "HEAD:main"], cwd=ROOT, check=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True, help="Publishing date in YYYY-MM-DD format")
    args = parser.parse_args()
    datetime.strptime(args.date, "%Y-%m-%d")

    page_id = os.getenv("META_PAGE_ID", "").strip()
    token = os.getenv("META_PAGE_ACCESS_TOKEN", "").strip()
    if not page_id or not page_id.isdigit() or not token:
        raise ValueError("Missing or invalid META_PAGE_ID / META_PAGE_ACCESS_TOKEN GitHub Actions secrets.")

    source_path = ROOT / "posts" / f"{args.date}.json"
    if not source_path.is_file():
        print(f"No Instagram Feed manifest for {args.date}; nothing to publish.")
        return 0
    source = json.loads(source_path.read_text(encoding="utf-8"))
    if source.get("date") != args.date:
        raise ValueError("Source manifest date does not match its filename.")

    eligible = []
    for post in source.get("posts", []):
        # Run after the Instagram Feed workflow. Do not publish drafts or
        # posts whose Instagram publishing did not complete successfully.
        if post.get("status") == "published" and post.get("media_surface", "FEED") == "FEED":
            eligible.append(post)
    if not eligible:
        print("No successfully published Instagram Feed posts to mirror to Facebook.")
        return 0

    state_path = ROOT / "facebook" / f"{args.date}.json"
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
    else:
        state = {"date": args.date, "posts": {}}
    if state.get("date") != args.date or not isinstance(state.get("posts"), dict):
        raise ValueError("Facebook state file has an invalid structure.")

    for post in eligible:
        post_id = str(post.get("id", "")).strip()
        if not post_id:
            raise ValueError("An Instagram Feed entry is missing its post id.")
        caption = caption_for(post)
        urls = image_urls_for(post)
        item = state["posts"].setdefault(post_id, {"status": "queued", "photo_ids": []})
        status = item.get("status")

        if status == "published":
            print(f"Skipping already-published Facebook post {post_id}.")
            continue
        if status in {"uploading_photo", "publishing"}:
            print(f"MANUAL CHECK REQUIRED: {post_id} is in ambiguous state {status}; not retrying to avoid duplicates.")
            continue
        if status not in {"queued", "photos_ready"}:
            raise ValueError(f"Unsupported Facebook status {status!r} for {post_id}.")

        photo_ids = item.get("photo_ids", [])
        if not isinstance(photo_ids, list) or len(photo_ids) > len(urls):
            raise ValueError(f"Invalid saved Facebook photo state for {post_id}.")

        while len(photo_ids) < len(urls):
            index = len(photo_ids)
            # Save a pre-request marker. If Meta accepts the upload but the
            # response is lost, a retry will stop for manual review.
            item["status"] = "uploading_photo"
            item["uploading_photo_index"] = index
            commit_state(state_path, state, f"Start Facebook photo upload {index + 1} for {post_id}")

            result = graph_post(
                f"{page_id}/photos",
                {"url": urls[index], "published": "false", "access_token": token},
                token,
            )
            photo_id = str(result.get("id", ""))
            if not photo_id:
                raise FacebookAPIError(f"Meta returned no photo ID for {post_id}, image {index + 1}.")
            photo_ids.append(photo_id)
            item["photo_ids"] = photo_ids
            item.pop("uploading_photo_index", None)
            item["status"] = "photos_ready"
            commit_state(state_path, state, f"Save Facebook photo {index + 1} for {post_id}")

        # Mark before publishing so a lost response cannot trigger a duplicate.
        item["status"] = "publishing"
        item["publish_started_at"] = now_utc()
        commit_state(state_path, state, f"Mark Facebook post publishing: {post_id}")

        params = {"message": caption, "access_token": token}
        for index, photo_id in enumerate(photo_ids):
            params[f"attached_media[{index}]"] = json.dumps({"media_fbid": photo_id}, separators=(",", ":"))
        result = graph_post(f"{page_id}/feed", params, token)
        fb_post_id = str(result.get("id", ""))
        if not fb_post_id:
            raise FacebookAPIError(f"Meta returned no Page post ID for {post_id}.")

        item["status"] = "published"
        item["facebook_post_id"] = fb_post_id
        item["published_at"] = now_utc()
        commit_state(state_path, state, f"Mark Facebook post published: {post_id}")
        print(f"Published Facebook Page post for {post_id}; Page post ID: {fb_post_id}")

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FacebookAPIError, ValueError, OSError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        print(f"Facebook publishing stopped safely: {exc}", file=sys.stderr)
        raise SystemExit(1)
