# Instagram auto-posting

A GitHub Actions workflow (`.github/workflows/instagram.yml`) runs daily and posts the next page of
the book to Instagram when 3 days have passed since the last post (`interval_days` in
`instagram/config.json`). After the last page it loops back to page 1. Progress is kept in
`instagram/state.json`, which the workflow commits back. It runs in the cloud, so your Mac can be off.

Instagram fetches the image from a public URL, so the pages must be served by GitHub Pages
(`instagram-4x5/page-NNN.jpg` at the site root; the page count is read from that folder, so new pages
are picked up automatically).

## Your one-time steps

1. **Meta developer app.** https://developers.facebook.com/apps > Create app (use case: Other, type:
   Business). Add the **Instagram** product > *API setup with Instagram login*.
2. **Tester.** Under *Instagram Testers* add your Instagram Creator account, then accept the invite in
   the Instagram app (Settings > Apps and websites > Tester invitations). In Development mode posting
   to your own account needs no App Review.
3. **Token.** On the same screen, *Generate token* for your account with the permissions
   `instagram_business_basic` and `instagram_business_content_publish`. Copy the token and the
   Instagram account ID shown.
4. **Repository secrets.** In the GitHub repo: Settings > Secrets and variables > Actions > New
   repository secret:
   - `IG_ACCESS_TOKEN` = the token
   - `IG_USER_ID` = the account ID
5. **Test.** The workflow is committed switched off. Actions tab > "Post next page to Instagram" >
   *Enable workflow* (this also starts the daily schedule), then Run workflow with *Dry run* ticked, then once
   without it (tick *force*) to really post page 1.

## Token lifetime (important)
Tokens last 60 days. Two options:
- **Automatic (recommended):** create a fine-grained personal access token limited to this repo with
  *Secrets: read and write*, and save it as secret `GH_ADMIN_TOKEN`. The workflow then refreshes
  the Instagram token every 30 days and stores the new one.
- **Manual:** without it, regenerate the token (step 3) and update `IG_ACCESS_TOKEN` about every 2 months.
  When it expires the workflow fails and GitHub emails you.

## Notes
- Change rhythm: edit `interval_days`. Restart position: edit `next_page` in `instagram/state.json`.
- Failed posts are retried on the next daily run.
- Looped pages are real reposts; delete old ones on Instagram if you prefer a tidy grid.
- `prepare_images.py` makes 4:5 JPEGs from new page images (pip install pillow); the existing
  `instagram-4x5/` already contains them.
- Never commit the token. It belongs only in repository secrets.
