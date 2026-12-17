#!/usr/bin/env python3
"""Post the next page of the book to LinkedIn (personal profile) via the Posts API.

Mirrors instagram/post_next_page.py: run daily, it posts only when `interval_days`
have passed, tracks progress in state.json, and loops back to page 1 after the last page.
Unlike Instagram, LinkedIn takes the image bytes, so the image is read from the checkout.

  python3 linkedin/post_next_page.py [--force] [--dry-run] [--status] [--set-next N]

Env: LINKEDIN_ACCESS_TOKEN (required to post). LINKEDIN_PERSON_ID is optional; if absent
it is looked up via /v2/userinfo (needs the "Sign In with LinkedIn using OpenID Connect" product).
Standard library only.
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CONFIG_PATH = os.path.join(HERE, "config.json")
STATE_PATH = os.path.join(HERE, "state.json")
API = "https://api.linkedin.com"


def load_json(path, default):
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return default


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def log(msg):
    print(f"{dt.datetime.now().isoformat(timespec='seconds')} {msg}", flush=True)


def request(method, url, token, version, body=None, raw=None, content_type=None):
    headers = {"Authorization": f"Bearer {token}", "LinkedIn-Version": version,
               "X-Restli-Protocol-Version": "2.0.0"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if raw is not None:
        data = raw
        headers["Content-Type"] = content_type or "application/octet-stream"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            text = r.read().decode()
            return (json.loads(text) if text else {}), dict(r.headers)
    except urllib.error.HTTPError as e:
        hint = ""
        if e.code in (400, 426):
            hint = " (if this mentions the version, update linkedin_version in config.json)"
        raise RuntimeError(f"HTTP {e.code} from {url}: {e.read().decode(errors='replace')}{hint}")


def images_dir(cfg):
    return os.path.join(ROOT, cfg["images_dir"])


def total_pages(cfg):
    d = images_dir(cfg)
    if os.path.isdir(d):
        n = len([f for f in os.listdir(d) if f.startswith("page-") and f.endswith(".jpg")])
        if n:
            return n
    return cfg["total_pages"]


def caption_for(cfg, n, total):
    return cfg["caption_template"].format(n=n, total=total)


def person_urn(token, version):
    pid = os.environ.get("LINKEDIN_PERSON_ID")
    if pid:
        return pid if pid.startswith("urn:") else f"urn:li:person:{pid}"
    info, _ = request("GET", f"{API}/v2/userinfo", token, version)
    return f"urn:li:person:{info['sub']}"


def publish(cfg, token, n, total):
    v = cfg["linkedin_version"]
    owner = person_urn(token, v)
    init, _ = request("POST", f"{API}/rest/images?action=initializeUpload", token, v,
                      body={"initializeUploadRequest": {"owner": owner}})
    upload_url = init["value"]["uploadUrl"]
    image_urn = init["value"]["image"]
    path = os.path.join(images_dir(cfg), f"page-{n:03d}.jpg")
    with open(path, "rb") as f:
        request("PUT", upload_url, token, v, raw=f.read(), content_type="image/jpeg")
    log(f"Uploaded {path} as {image_urn}")
    _, headers = request("POST", f"{API}/rest/posts", token, v, body={
        "author": owner,
        "commentary": caption_for(cfg, n, total),
        "visibility": "PUBLIC",
        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
        "content": {"media": {"id": image_urn, "altText": cfg["alt_text_template"].format(n=n, total=total)}},
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    })
    return headers.get("x-restli-id") or headers.get("X-RestLi-Id", "unknown")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--set-next", type=int)
    args = ap.parse_args()

    cfg = load_json(CONFIG_PATH, None)
    if cfg is None:
        sys.exit(f"Missing {CONFIG_PATH}")
    state = load_json(STATE_PATH, {"next_page": cfg.get("start_page", 1), "last_posted_at": None, "posted": []})
    if args.set_next:
        state["next_page"] = args.set_next
        save_json(STATE_PATH, state)
        print(f"Next page set to {args.set_next}")
        return

    total = total_pages(cfg)
    now = dt.datetime.now(dt.timezone.utc)
    last = state.get("last_posted_at")
    due = True
    if last:
        due = now - dt.datetime.fromisoformat(last) >= dt.timedelta(days=cfg["interval_days"]) - dt.timedelta(hours=cfg.get("slack_hours", 6))
    nxt = state["next_page"]
    if nxt > total:
        nxt = 1
        state["cycle"] = state.get("cycle", 1) + 1
        log(f"Reached the end of the book; starting cycle {state['cycle']} at page 1")

    if args.status:
        print(f"Next page: {nxt} of {total}; last posted: {last or 'never'}; due now: {due}")
        return
    if not due and not args.force:
        log(f"Not due yet (last post {last}, interval {cfg['interval_days']}d).")
        return
    if args.dry_run:
        log(f"[dry-run] would post page {nxt} of {total} from {images_dir(cfg)}")
        log(f"[dry-run] caption: {caption_for(cfg, nxt, total)!r}")
        return

    token = os.environ.get("LINKEDIN_ACCESS_TOKEN")
    if not token:
        sys.exit("Set LINKEDIN_ACCESS_TOKEN (see linkedin/SETUP.md)")
    try:
        post_id = publish(cfg, token, nxt, total)
    except RuntimeError as e:
        log(f"ERROR posting page {nxt}: {e}")
        sys.exit(1)
    state["posted"].append({"page": nxt, "post_id": post_id, "at": now.isoformat(), "cycle": state.get("cycle", 1)})
    state["last_posted_at"] = now.isoformat()
    state["next_page"] = nxt + 1
    save_json(STATE_PATH, state)
    log(f"Posted page {nxt} ({post_id})")


if __name__ == "__main__":
    main()
