# LinkedIn auto-posting

Same idea as the Instagram poster: `.github/workflows/linkedin.yml` runs daily and
`linkedin/post_next_page.py` posts the next page to your **personal profile** when `interval_days`
(default 7, edit `linkedin/config.json`) have passed, then loops back to page 1 after the last page.
It uploads the image from `pages/`, so no public-URL step is needed. Progress is committed to
`linkedin/state.json`. Until the secret below exists, the workflow does nothing.

## Your one-time steps

1. Go to https://www.linkedin.com/developers/apps and create an app. LinkedIn requires it to be
   associated with a Company Page; create a throwaway page for this if you don't have one.
2. On the app's **Products** tab, request **Share on LinkedIn** (self-serve, instant) and
   **Sign In with LinkedIn using OpenID Connect**.
3. Open LinkedIn's token generator, https://www.linkedin.com/developers/tools/oauth , choose your app, tick the
   scopes `openid`, `profile` and `w_member_social`, and generate an access token. Copy it.
4. Repo secret (Settings > Secrets and variables > Actions): `LINKEDIN_ACCESS_TOKEN` = the token.
   Optional: `LINKEDIN_PERSON_ID` (not needed; it is looked up automatically).
5. Actions tab > "Post next page to LinkedIn" > Run workflow: first with *Dry run*, then with *force*
   to post page 1 for real.

## Token lifetime
LinkedIn access tokens last about 60 days and, for ordinary apps, cannot be refreshed
automatically. Repeat step 3 and update the secret about every 2 months. When it expires the
workflow fails and GitHub emails you.

## Notes
- `linkedin_version` in `config.json` is the API version header (YYYYMM). LinkedIn retires old ones
  after about a year; if a post fails with a version error, set a recent one.
- Looped pages are real reposts; delete old ones on LinkedIn if you prefer.
- Never commit the token.
