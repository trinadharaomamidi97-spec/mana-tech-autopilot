#!/usr/bin/env python3
"""Publish queued Instagram Stories independently from Feed posts.

Persist each Meta container and the publishing state before media_publish so
an ambiguous API response never causes an automatic duplicate Story.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
API_VERSION = os.getenv("META_API_VERSION", "v27.0")
API_BASE = f"https://graph.facebook.com/{API_VERSION}"
PREFIX = (
    "https://raw.githubusercontent.com/"
    "trinadharaomamidi97-spec/mana-tech-autopilot/main/stories/images/"
)


class MetaAPIError(RuntimeError):
    pass


def call(method, edge, params):
    url = f"{API_BASE}/{edge.lstrip('/')}"
    body = urlencode(params).encode()
    if method.upper() == "GET":
        url += "?" + body.decode()
        body = None
    req = Request(
        url,
        data=body,
        headers={
            "User-Agent": "ManaTechTeluguAutoPilot/1.0",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method=method.upper(),
    )
    try:
        with urlopen(req, timeout=45) as response:
            result = json.loads(response.read().decode())
    except HTTPError as exc:
        try:
            result = json.loads(exc.read().decode())
        except Exception:
            raise MetaAPIError(f"Meta HTTP {exc.code}; response was not valid JSON.") from None
    except URLError as exc:
        raise MetaAPIError(f"Meta network error: {exc.reason}") from None
    except TimeoutError:
        raise MetaAPIError("Timed out contacting Meta.") from None

    if isinstance(result, dict) and result.get("error"):
        error = result["error"]
        details = [
            f"code={error.get('code', '?')}",
            f"subcode={error.get('error_subcode', '?')}",
            f"type={error.get('type', '?')}",
        ]
        if error.get("fbtrace_id"):
            details.append(f"fbtrace_id={error['fbtrace_id']}")
        message = error.get("message", "Unknown error")
        user_message = error.get("error_user_msg")
        if user_message:
            message += f"; user_message={user_message}"
        raise MetaAPIError(f"Meta API error ({', '.join(details)}): {message}")
    if not isinstance(result, dict):
        raise MetaAPIError("Meta returned an unexpected response.")
    return result


def save_manifest(manifest, path, message):
    path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    relative = path.relative_to(ROOT).as_posix()
    subprocess.run(
        ["git", "config", "user.name", "github-actions[bot]"],
        cwd=ROOT, check=True,
    )
    subprocess.run(
        ["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"],
        cwd=ROOT, check=True,
    )
    subprocess.run(["git", "add", relative], cwd=ROOT, check=True)
    changed = subprocess.run(
        ["git", "diff", "--cached", "--quiet"], cwd=ROOT, check=False
    )
    if changed.returncode == 0:
        return
    if changed.returncode != 1:
        raise RuntimeError("Could not inspect staged Story manifest changes.")
    subprocess.run(["git", "commit", "-m", message], cwd=ROOT, check=True)
    subprocess.run(["git", "push", "origin", "HEAD:main"], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True)
    args = parser.parse_args()
    datetime.strptime(args.date, "%Y-%m-%d")

    ig = os.getenv("META_IG_USER_ID", "").strip()
    token = os.getenv("META_ACCESS_TOKEN", "").strip()
    if not ig or not token:
        raise RuntimeError("Missing META_IG_USER_ID or META_ACCESS_TOKEN GitHub Actions secret.")

    path = ROOT / "stories" / f"{args.date}.json"
    if not path.is_file():
        raise RuntimeError(f"Story manifest not found: stories/{args.date}.json")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("date") != args.date:
        raise RuntimeError("Story manifest date mismatch.")

    stories = manifest.get("stories")
    if not isinstance(stories, list):
        raise RuntimeError("Story manifest must contain a stories array.")

    for story in stories:
        story_id = str(story.get("id", "unknown"))
        status = story.get("status")

        if status == "published":
            print(f"Skipping already-published Story {story_id}.")
            continue
        if status in ("publishing", "container_creating"):
            print(
                f"MANUAL CHECK REQUIRED: Story {story_id} has an ambiguous "
                f"{status} attempt; it will not be submitted again."
            )
            continue
        if status not in ("queued", "container_ready"):
            raise RuntimeError(f"Unsupported Story status for {story_id}: {status}")

        if status == "queued":
            url = str(story.get("image_url", ""))
            if not url.startswith(PREFIX + args.date + "/"):
                raise RuntimeError("Story image URL is outside the approved repository folder.")
            # Persist before container creation so an ambiguous Meta
            # response cannot cause a retry to create a second container.
            story["status"] = "container_creating"
            story["container_creation_started_at"] = datetime.now(timezone.utc).isoformat()
            save_manifest(
                manifest, path, f"Mark Instagram Story container creation started: {story_id}"
            )
            print(f"Creating Story container for {story_id}...")
            container = call(
                "POST",
                f"{ig}/media",
                {"image_url": url, "media_type": "STORIES", "access_token": token},
            )
            creation_id = str(container.get("id", ""))
            if not creation_id:
                raise RuntimeError("Meta did not return a Story container ID.")
            story["creation_id"] = creation_id
            story["status"] = "container_ready"
            story["container_created_at"] = datetime.now(timezone.utc).isoformat()
            save_manifest(
                manifest, path, f"Save Instagram Story container: {story_id}"
            )
        else:
            creation_id = str(story.get("creation_id", "")).strip()
            if not creation_id:
                raise RuntimeError(
                    f"Story {story_id} is container_ready but has no creation_id."
                )

        for _ in range(30):
            state = str(
                call(
                    "GET",
                    creation_id,
                    {"fields": "status_code", "access_token": token},
                ).get("status_code", "")
            ).upper()
            print(f"Story container status: {state}")
            if state == "FINISHED":
                break
            if state in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"Story container status is {state}.")
            time.sleep(10)
        else:
            raise RuntimeError("Story container processing timed out.")

        # Persist before publishing: if Meta accepts the request but its
        # response is lost, the next run will require a manual verification.
        story["status"] = "publishing"
        story["publish_started_at"] = datetime.now(timezone.utc).isoformat()
        save_manifest(
            manifest, path, f"Mark Instagram Story publishing: {story_id}"
        )

        result = call(
            "POST",
            f"{ig}/media_publish",
            {"creation_id": creation_id, "access_token": token},
        )
        media_id = str(result.get("id", ""))
        if not media_id:
            raise MetaAPIError("Meta did not return a published Story media ID.")

        story["status"] = "published"
        story["instagram_media_id"] = media_id
        story["published_at"] = datetime.now(timezone.utc).isoformat()
        save_manifest(
            manifest, path, f"Record Instagram Story published: {story_id}"
        )
        print(f"Published Instagram Story {story_id}; media ID {media_id}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Story publishing stopped safely: {exc}", file=sys.stderr)
        raise SystemExit(1)
