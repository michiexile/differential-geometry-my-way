# Bluesky auto-posting

Same pattern as the Instagram and LinkedIn posters: `.github/workflows/bluesky.yml` runs daily and
`bluesky/post_next_page.py` posts the next page (image from `pages/`, with alt text and a link to the
book) when `interval_days` (default 3, in `bluesky/config.json`) have passed, then loops after the last
page. Progress is committed to `bluesky/state.json`. Until the secrets exist, the workflow does nothing.

## Your one-time steps (about 2 minutes, no developer app)

1. In Bluesky: Settings > Privacy and security > **App passwords** > Add App Password (name it e.g.
   `book-poster`). Copy the password (looks like `xxxx-xxxx-xxxx-xxxx`). Do not use your login password.
2. Repo secrets (Settings > Secrets and variables > Actions):
   - `BSKY_HANDLE` = your handle, e.g. `you.bsky.social`
   - `BSKY_APP_PASSWORD` = the app password
3. Actions tab > "Post next page to Bluesky" > Run workflow: first *Dry run*, then *force* for page 1.

App passwords do not expire; revoke one in the same settings screen if needed.

## Notes
- Bluesky allows images up to about 1 MB; the current pages are well under. The script refuses to post a larger one.
- Text is limited to 300 characters; edit `text_template` in `config.json`.
