# Instagram auto-posting

A GitHub Actions workflow (`.github/workflows/instagram.yml`) runs daily and posts the next page of
the book to Instagram when 3 days have passed since the last post (`interval_days` in
`instagram/config.json`). After the last page it loops back to page 1. Progress is kept in
`instagram/state.json`, which the workflow commits back. It runs in the cloud, so your Mac can be off.

Instagram fetches the image from a public URL, so the pages must be served by GitHub Pages
(`instagram-4x5/page-NNN.jpg` at the site root; the page count is read from that folder, so new pages
are picked up automatically).

## Your one-time steps

Meta currently pushes new apps onto **Unified Login** (no "API with Instagram Login" option). Use that.
Meta renames these screens often, so treat names below as approximate.

1. **App.** https://developers.facebook.com/apps > Create app, use case for managing content on
   Instagram. Add your Instagram Creator account (Instagram must be Professional).
2. **Redirect URL.** The login flow needs one, but you only use it once. Use
   `https://michiexile.github.io/differential-geometry-my-way/` (any HTTPS URL you control works;
   nothing needs to be running there). Add it as an allowed redirect/callback URL in the app's login settings.
3. **Configuration.** In the Unified Login setup, create a configuration that includes your Instagram
   professional account and the permissions `instagram_basic` and `instagram_content_publish`. Meta then
   gives you a login URL (it contains `client_id`, `config_id`, `redirect_uri`).
4. **Authorise.** Open that login URL in a browser logged in as you and approve. You are redirected to
   your URL with `?code=XXXX` in the address bar (the page itself may not matter). Copy the code quickly,
   it is single use and short-lived.
5. **Exchange the code** on your computer (needs the app ID and app secret from App settings > Basic):
   ```
   META_APP_ID=... META_APP_SECRET=... python3 instagram/exchange_code.py "https://michiexile.github.io/differential-geometry-my-way/" CODE
   ```
   It prints the access token and the Instagram account ID(s). Never commit or share the app secret.
6. **Repository secrets** (Settings > Secrets and variables > Actions): `IG_ACCESS_TOKEN` = the token,
   `IG_USER_ID` = the Instagram account ID.
7. **API host.** `config.json` already uses `graph.facebook.com` (right for Unified Login tokens). Only if you
   end up with an Instagram-Login token, set `"graph_host": "graph.instagram.com"`.
8. **Test.** Actions tab > "Post next page to Instagram" > Run workflow with *Dry run*, then with *force*.

## Token lifetime (important)
The exchange output says if/when the token expires. If it does (60 days), repeat steps 4 to 6. For
Instagram-Login tokens only, there is also automatic refresh:
- **Automatic (recommended):** create a fine-grained personal access token limited to this repo with
  *Secrets: read and write*, and save it as secret `GH_ADMIN_TOKEN`. The workflow then refreshes
  the Instagram token every 30 days and stores the new one.
- **Manual:** without it, repeat steps 4 to 6 and update `IG_ACCESS_TOKEN` about every 2 months.
  When it expires the workflow fails and GitHub emails you.

## Notes
- Change rhythm: edit `interval_days`. Restart position: edit `next_page` in `instagram/state.json`.
- Failed posts are retried on the next daily run.
- Looped pages are real reposts; delete old ones on Instagram if you prefer a tidy grid.
- `prepare_images.py` makes 4:5 JPEGs from new page images (pip install pillow); the existing
  `instagram-4x5/` already contains them.
- Never commit the token. It belongs only in repository secrets.
