#!/usr/bin/env python3
"""Unified Login helper: turn the ?code=... from the login redirect into an access token.

Run on your own computer (it needs your app secret, which must never go into the repo):

  META_APP_ID=... META_APP_SECRET=... python3 instagram/exchange_code.py REDIRECT_URI CODE

CODE is the value after `code=` in the address bar after you authorise (drop any trailing `#_=_`).
Prints the access token, when it expires, and the Instagram account IDs the token may publish to.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

VERSION = os.environ.get("GRAPH_VERSION", "v23.0")


def get(url, params):
    try:
        with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(params), timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')}")


app_id, secret = os.environ.get("META_APP_ID"), os.environ.get("META_APP_SECRET")
if not (app_id and secret and len(sys.argv) == 3):
    sys.exit(__doc__)
redirect_uri, code = sys.argv[1], sys.argv[2].split("#")[0]
tok = get(f"https://graph.facebook.com/{VERSION}/oauth/access_token",
          {"client_id": app_id, "client_secret": secret, "redirect_uri": redirect_uri, "code": code})
token = tok["access_token"]
print("ACCESS TOKEN:", token)
print("expires_in:", tok.get("expires_in", "not given (may not expire)"))
dbg = get(f"https://graph.facebook.com/{VERSION}/debug_token",
          {"input_token": token, "access_token": f"{app_id}|{secret}"})["data"]
print("token type:", dbg.get("type"), "| expires_at:", dbg.get("expires_at"), "| scopes:", dbg.get("scopes"))
for g in dbg.get("granular_scopes", []):
    print("granular:", g)
print("\nThe Instagram account ID is usually in a target_ids list above (for instagram_content_publish).")
