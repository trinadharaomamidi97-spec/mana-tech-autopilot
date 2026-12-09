# Mana Tech Telugu — Manual Stock-Video Reel Engine

This is an independent, manually triggered video workflow. It does not publish to Instagram/Facebook, call Meta APIs, use the Cloudflare image pipeline, or modify photo manifests.

## Output
- One 40-second MP4, 1080×1920 (9:16), 30 fps, H.264 video and AAC 48 kHz audio.
- Five 8-second scenes with Telugu male narration generated locally by Indic Tiny TTS Telugu (ONNX).
- Scene-specific narration audio is synchronized to its corresponding video scene.
- Telugu subtitles are burned into the MP4 and also supplied as a separate SRT.
- `manifest.json` records scene text, evidence URLs, footage source, asset IDs, and licence notes; `caption.txt` includes the voice-model attribution.

## Zero-cost setup

Add these repository Actions secrets (Settings → Secrets and variables → Actions):

1. `GEMINI_API_KEY` — Google AI Studio API key for creating the Telugu script and scene plan. Use only an available free-tier quota.
2. `PIXABAY_API_KEY` — Pixabay API key for searching/downloading footage.

There is **no Google Cloud service-account key, paid TTS API, billing account, or paid fallback** in this workflow. The Telugu speech model is downloaded and run locally on the GitHub runner. GitHub runner minutes, Gemini free-tier quotas, and Pixabay access are subject to their providers' limits and terms; stop if a provider asks for payment or billing activation.

## Voice model and attribution

- Model: [Indic Tiny TTS Telugu](https://huggingface.co/sulabhkatiyar/indic-tiny-tts-telugu)
- Voice: `male`
- Runtime: ONNX Runtime on CPU; no speech API key is used.
- Model weights: CC-BY-4.0. Commercial use is permitted with attribution to Indic Tiny TTS Telugu and the AI4Bharat Rasa dataset.
- The generated caption and manifest include attribution. Keep these credits with the published Reel.
- The model provides a calm reading style. Listen to the output and correct pronunciation before publishing; uncommon names and English loanwords may need Telugu-script spellings.

## Run

GitHub → Actions → **Generate manual stock-video Reel** → Run workflow. Enter one clear topic. Download the MP4 and metadata from the Actions artifact (3-day retention), review facts and rights, then publish manually.

The first run downloads the model weights, so it may take longer. The workflow stops if a scene's speech exceeds its 8-second slot rather than silently cutting off the narration. Shorten that scene's script and run again.

## Footage and rights

Pixabay footage is retrieved through its official API. Its content licence allows use in creative works but prohibits standalone redistribution. This workflow combines clips with original Telugu narration and editorial sequencing; do not re-upload footage as a bare clip. Review people, trademarks, logos, property and other third-party rights before publishing. Keep the manifest with the Reel.

NASA Image and Video Library search is implemented as a discovery helper, but NASA clips are **not automatically inserted** in this release. NASA collections can include third-party content; an asset must be individually reviewed against NASA's media guidelines before it is used.

AI-generated evidence URLs are leads, not verified facts. Check each factual claim and its source manually before publishing.

## Isolation

- `workflow_dispatch` only; no schedule or push trigger.
- Separate concurrency group and read-only repository permissions.
- No Meta publishing, Instagram/Facebook tokens, Cloudflare calls, or existing workflow changes.
- No repository write/commit is performed by the workflow.
