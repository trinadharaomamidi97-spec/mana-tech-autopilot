# Facebook Page Publisher

This is a separate Facebook Page publishing module for Mana Tech Telugu. It mirrors only Instagram Feed entries that have already reached `status: "published"` and `media_surface: "FEED"` in the dated source manifest.

## Isolation guarantee

- Does not edit `instagram-publisher/`.
- Does not edit either existing Instagram workflow.
- Does not change Instagram secrets.
- Reads `posts/YYYY-MM-DD.json` only.
- Stores its own state in `facebook/YYYY-MM-DD.json`.
- Uses its own `META_PAGE_ID` and `META_PAGE_ACCESS_TOKEN` secrets.
- Runs as a separate GitHub Actions workflow.

The Facebook workflow is scheduled for 9:30 PM India time, after the existing Instagram Feed and retry schedules. It can also be started manually from Actions.

## Required GitHub Actions secrets

Add these repository secrets before enabling the workflow:

- `META_PAGE_ID`: numeric Facebook Page ID for Mana Tech Telugu.
- `META_PAGE_ACCESS_TOKEN`: Page access token with `pages_manage_posts`, `pages_read_engagement`, and `pages_show_list` permissions, and a user who has the Page's `CREATE_CONTENT` task.

Do not paste access tokens into chat or commit them to the repository. Keep this token separate from `META_ACCESS_TOKEN` so the Instagram credential is not changed.

## Publishing behavior

- Single-photo entries publish as a one-photo Page post.
- Carousel entries upload each photo as unpublished, then publish one Page post containing the uploaded photos.
- Captions are assembled from the existing title, description, call to action, and hashtags.
- Facebook status is stored independently from Instagram status.
- The workflow will not publish drafts or Instagram entries that failed to publish.
- If a request may have reached Meta but its response was lost, the state is marked for manual review instead of blindly retrying and risking duplicates.

## API

Uses Meta Graph API Page Photos and Page Feed endpoints. See the official [Page Photos](https://developers.facebook.com/docs/graph-api/reference/page/photos/) documentation.
