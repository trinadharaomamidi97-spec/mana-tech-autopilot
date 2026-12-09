# Mana Tech Telugu — Manual Stock-Video Reel Engine

This is an independent, manually triggered video workflow. It does not publish to Instagram/Facebook, call Meta APIs, use the Cloudflare image pipeline, or modify photo manifests.

## Output
- One 40-second MP4, 1080×1920 (9:16), 30 fps, H.264 video and AAC 48 kHz narration.
- Telugu male narration using Google's `te-IN-Standard-B` voice by default.
- Five 8-second scenes. Each scene gets a separate English footage query based on its Telugu narration.
- `manifest.json` with scene text, evidence URLs, footage source, asset IDs and licence notes; `caption.txt` and `subtitles.srt`.

## One-time repository setup

Add these repository Actions secrets (Settings → Secrets and variables → Actions):
1. `GEMINI_API_KEY` — Google AI Studio API key for creating the Telugu script and scene plan. The prompt requests web-grounded factual claims and evidence URLs.
2. `PIXABAY_API_KEY` — Pixabay API key for searching/downloading footage.
3. `GOOGLE_TTS_SERVICE_ACCOUNT_JSON` — complete JSON key for a Google Cloud service account with Text-to-Speech API enabled.

Google Cloud Text-to-Speech may require billing. Standard voices have usage-based pricing/free quotas that can change; check current Google pricing before enabling it. This workflow does not create a billing account or enable billing. If credentials are missing, it stops before rendering.

## Run
GitHub → Actions → **Generate manual stock-video Reel** → Run workflow. Enter one clear topic. Download the MP4 and metadata from the Actions artifact (3-day retention), review facts and rights, then publish manually.

## Footage and rights
Pixabay footage is retrieved through its official API. Its content licence allows use in creative works but prohibits standalone redistribution. This workflow combines clips with original Telugu narration and editorial sequencing; do not re-upload the footage as a bare clip. Review people, trademarks, logos, property and other third-party rights before publishing. Keep the manifest with the Reel.

NASA Image and Video Library search is implemented as a discovery helper in the engine, but NASA clips are **not automatically inserted** in this first safe release. NASA collections can include third-party content; an asset must be individually reviewed against NASA's media guidelines before it is used. This avoids silently treating every NASA search result as cleared for reuse.

## Isolation
- `workflow_dispatch` only; no schedule or push trigger.
- Separate concurrency group and read-only repository permissions.
- No Meta publishing, Instagram/Facebook tokens, Cloudflare calls, or existing workflow changes.
- No repository write/commit is performed by the workflow.
