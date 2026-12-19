#!/usr/bin/env python3
"""Post the next page of the book to Bluesky (AT Protocol), one page per run when due.

Mirrors instagram/ and linkedin/: daily workflow, posts only when `interval_days` have passed,
state in state.json, loops back to page 1 after the last page. The image is uploaded from the
checkout. Bluesky limits: image under ~1 MB, text under 300 characters.

  python3 bluesky/post_next_page.py [--force] [--dry-run] [--status] [--set-next N]

Env: BSKY_HANDLE (e.g. you.bsky.social), BSKY_APP_PASSWORD (an App Password, not your login password).
Standard library only (image size is read from the JPEG header).
"""
import argparse
import datetime as dt
import json
import os
import struct
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CONFIG_PATH = os.path.join(HERE, "config.json")
STATE_PATH = os.path.join(HERE, "state.json")
MAX_IMAGE_BYTES = 976 * 1024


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


def call(url, body=None, raw=None, content_type=None, token=None):
    headers = {}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if raw is not None:
        data = raw
        headers["Content-Type"] = content_type
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} from {url}: {e.read().decode(errors='replace')}")


def jpeg_size(path):
    with open(path, "rb") as f:
        data = f.read()
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    raise RuntimeError(f"Cannot read size of {path}")


def total_pages(cfg):
    d = os.path.join(ROOT, cfg["images_dir"])
    if os.path.isdir(d):
        n = len([f for f in os.listdir(d) if f.startswith("page-") and f.endswith(".jpg")])
        if n:
            return n
    return cfg["total_pages"]


def link_facets(text):
    """Make http(s) URLs clickable. Bluesky facet offsets are UTF-8 byte offsets."""
    import re
    facets = []
    for m in re.finditer(r"https?://[^\s]+", text):
        url = m.group(0).rstrip(".,)")
        start = len(text[:m.start()].encode())
        facets.append({"index": {"byteStart": start, "byteEnd": start + len(url.encode())},
                       "features": [{"$type": "app.bsky.richtext.facet#link", "uri": url}]})
    return facets


def publish(cfg, n, total):
    handle, pw = os.environ["BSKY_HANDLE"].strip(), os.environ["BSKY_APP_PASSWORD"].strip()
    host = cfg.get("pds_host", "https://bsky.social")
    sess = call(f"{host}/xrpc/com.atproto.server.createSession", {"identifier": handle, "password": pw})
    jwt, did = sess["accessJwt"], sess["did"]
    path = os.path.join(ROOT, cfg["images_dir"], f"page-{n:03d}.jpg")
    if os.path.getsize(path) > MAX_IMAGE_BYTES:
        raise RuntimeError(f"{path} is over Bluesky's ~1 MB image limit")
    w, h = jpeg_size(path)
    with open(path, "rb") as f:
        blob = call(f"{host}/xrpc/com.atproto.repo.uploadBlob", raw=f.read(), content_type="image/jpeg", token=jwt)["blob"]
    text = cfg["text_template"].format(n=n, total=total)
    record = {
        "$type": "app.bsky.feed.post",
        "text": text,
        "facets": link_facets(text),
        "createdAt": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
        "langs": ["en"],
        "embed": {"$type": "app.bsky.embed.images", "images": [{
            "alt": cfg["alt_text_template"].format(n=n, total=total),
            "image": blob,
            "aspectRatio": {"width": w, "height": h},
        }]},
    }
    res = call(f"{host}/xrpc/com.atproto.repo.createRecord", {
        "repo": did, "collection": "app.bsky.feed.post", "record": record}, token=jwt)
    return res["uri"]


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
    text = cfg["text_template"].format(n=nxt, total=total)
    if len(text) > 300:
        sys.exit(f"Post text is {len(text)} characters; Bluesky allows 300. Shorten text_template.")
    if args.dry_run:
        log(f"[dry-run] would post page {nxt} of {total}; text: {text!r}")
        return
    if not (os.environ.get("BSKY_HANDLE") and os.environ.get("BSKY_APP_PASSWORD")):
        sys.exit("Set BSKY_HANDLE and BSKY_APP_PASSWORD (see bluesky/SETUP.md)")
    try:
        uri = publish(cfg, nxt, total)
    except RuntimeError as e:
        log(f"ERROR posting page {nxt}: {e}")
        sys.exit(1)
    state["posted"].append({"page": nxt, "uri": uri, "at": now.isoformat(), "cycle": state.get("cycle", 1)})
    state["last_posted_at"] = now.isoformat()
    state["next_page"] = nxt + 1
    save_json(STATE_PATH, state)
    log(f"Posted page {nxt} ({uri})")


if __name__ == "__main__":
    main()
