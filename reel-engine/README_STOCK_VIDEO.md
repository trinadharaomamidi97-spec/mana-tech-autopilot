# Mana Tech Telugu — Daily Automatic Stock-Video Reel

This is a separate daily Reel generator. It does not publish to Instagram/Facebook and does not modify the existing Instagram automation, Meta credentials, Cloudflare pipeline, photo manifests, or other scheduled workflows.

## Daily output
- Scheduled for 9:23 AM India time (GitHub can delay scheduled jobs during high load).
- One 40-second vertical MP4 (2160×3840 (4K render resolution; source media resolution varies), 30 fps), with wrapped Telugu subtitles placed inside safe margins and timed per scene.
- A quiet original ambient instrumental bed is synthesized locally and mixed under the male Telugu narration. No downloaded song, music API, paid licence or subscription is required.
- Four 10-second scenes, Telugu male narration, burned-in Telugu subtitles and separate SRT.
- Automatically selects a prepared Telugu story; no daily topic entry or approval.
- Searches Wikimedia Commons separately for each scene. Candidate media must match the scene query or story topic; unrelated generic fallback footage is rejected. If no relevant video exists, it tries a relevant still image with cinematic pan/zoom; if neither is found, the run fails rather than showing unrelated visuals.
- Uploads MP4, caption, subtitles and licence/source manifest as a GitHub Actions artifact for 7 days.

## Cost and credentials
- No Gemini, Pixabay, Pexels, Google Cloud TTS, API secrets, billing account, payment method or paid fallback.
- Male Telugu narration runs locally on the GitHub runner using Indic Tiny TTS Telugu (ONNX).
- Media comes from the public Wikimedia Commons API. Scene/topic relevance is checked against Commons file titles and descriptions; relevance metadata is stored in the manifest. Each selected file's creator, licence and file page are recorded in the output.
- Public GitHub-hosted runner usage is subject to GitHub's current terms and fair-use policies. Commons, Hugging Face and GitHub can be temporarily unavailable or rate-limit requests. Daily generation is the configured target, not an unconditional delivery guarantee.

## First-time activation
GitHub scheduled workflows only run when the workflow file is on the repository's default branch. This workflow is currently isolated on branch poc/zero-cost-telugu-tts. Review and merge only this project's changes before the daily schedule can activate. No existing Instagram workflow needs to be edited.

After it is on the default branch:
1. Open GitHub → Actions → Daily automatic Telugu stock-video Reel.
2. Run workflow once for the first test, leaving topic blank.
3. Download the MP4 from the completed run's Artifacts section.
4. Daily scheduled runs create a new artifact; download it within 7 days.

## Editorial and media review
Prepared scripts are in script_bank.json, with source links for review. Commons media is individually licensed: retain the generated credits and follow each file's licence conditions. Indic Tiny TTS Telugu is CC-BY-4.0; its attribution is included in the generated caption.

## Isolation
No Meta publishing endpoints or tokens, no secrets, no repository write permission, and no edits to the existing Instagram automation.
