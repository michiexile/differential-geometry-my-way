#!/usr/bin/env python3
"""Post the next page of the book to Instagram via the Instagram API (content publishing).

Run it on a schedule (e.g. daily via launchd). It only posts when at least
`interval_days` have passed since the last post, so the schedule can be tighter
than the posting rhythm; changing the rhythm is a one-line edit in config.json.

Usage:
  python3 post_next_page.py            # post if due
  python3 post_next_page.py --force    # post next page now, ignoring the interval
  python3 post_next_page.py --dry-run  # show what would happen, call nothing
  python3 post_next_page.py --status   # show progress and token health
  python3 post_next_page.py --set-next 12   # next page to post will be page 12

Standard library only.
"""
import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config.json")
STATE_PATH = os.path.join(HERE, "state.json")
ENV_PATH = os.path.join(HERE, ".env")
LOG_PATH = os.path.join(HERE, "post_log.txt")


def log(msg):
    line = f"{dt.datetime.now().isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    if not os.environ.get("CI"):
        with open(LOG_PATH, "a") as f:
            f.write(line + "\n")


def load_json(path, default):
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return default


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def load_env():
    env = {}
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip().strip('"').strip("'")
    for k in ("IG_ACCESS_TOKEN", "IG_USER_ID"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    for k in ("IG_ACCESS_TOKEN", "IG_USER_ID"):
        if k in env:
            env[k] = env[k].strip().strip('"').strip("'")
    return env


def save_token(token):
    # In CI the token lives in a repository secret: hand the new value to the workflow via a file.
    out = os.environ.get("IG_TOKEN_OUT")
    if out:
        with open(out, "w") as f:
            f.write(token)
        return
    lines = []
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH) as f:
            lines = [l.rstrip("\n") for l in f if not l.startswith("IG_ACCESS_TOKEN=")]
    lines.append(f"IG_ACCESS_TOKEN={token}")
    with open(ENV_PATH, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(ENV_PATH, 0o600)


def api(method, url, params):
    data = urllib.parse.urlencode(params).encode()
    if method == "GET":
        req = urllib.request.Request(url + "?" + data.decode())
    else:
        req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise RuntimeError(f"HTTP {e.code} from {url}: {body}")


def total_pages(cfg):
    """If images_dir is set, count page-NNN.jpg files there so new pages are picked up automatically."""
    d = cfg.get("images_dir")
    if d:
        d = os.path.join(HERE, d)
        if os.path.isdir(d):
            n = len([f for f in os.listdir(d) if f.startswith("page-") and f.endswith(".jpg")])
            if n:
                return n
    return cfg["total_pages"]


def page_url(cfg, n):
    return cfg["image_url_template"].format(n=n)


def caption_for(cfg, n):
    return cfg["caption_template"].format(n=n, total=cfg["total_pages"])


def maybe_refresh_token(cfg, env, state, dry):
    """Long-lived tokens last 60 days and can be refreshed after 24h. Refresh every ~30 days."""
    if cfg.get("graph_host", "graph.instagram.com") != "graph.instagram.com":
        return env["IG_ACCESS_TOKEN"]  # Facebook-issued tokens are not refreshed this way
    if os.environ.get("CI") and os.environ.get("IG_REFRESH") != "1":
        return env["IG_ACCESS_TOKEN"]  # in CI, only refresh when the workflow can store the new token
    last = state.get("token_refreshed_at")
    now = dt.datetime.now(dt.timezone.utc)
    if last and (now - dt.datetime.fromisoformat(last)).days < cfg.get("token_refresh_days", 30):
        return env["IG_ACCESS_TOKEN"]
    if dry:
        log("[dry-run] would refresh token")
        return env["IG_ACCESS_TOKEN"]
    try:
        res = api("GET", f"https://graph.instagram.com/refresh_access_token",
                  {"grant_type": "ig_refresh_token", "access_token": env["IG_ACCESS_TOKEN"]})
        save_token(res["access_token"])
        state["token_refreshed_at"] = now.isoformat()
        save_json(STATE_PATH, state)
        log(f"Token refreshed (valid {res.get('expires_in', '?')}s)")
        return res["access_token"]
    except RuntimeError as e:
        log(f"WARNING: token refresh failed: {e}")
        return env["IG_ACCESS_TOKEN"]


def publish(cfg, env, token, n):
    base = f"https://{cfg.get('graph_host', 'graph.instagram.com')}/{cfg.get('api_version', 'v23.0')}"
    uid = env["IG_USER_ID"]
    created = api("POST", f"{base}/{uid}/media", {
        "image_url": page_url(cfg, n),
        "caption": caption_for(cfg, n),
        "access_token": token,
    })
    cid = created["id"]
    log(f"Created media container {cid}")
    for _ in range(30):  # up to ~2.5 min
        st = api("GET", f"{base}/{cid}", {"fields": "status_code", "access_token": token})
        code = st.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Container status {code}: {st}")
        time.sleep(5)
    else:
        raise RuntimeError("Timed out waiting for container to finish processing")
    pub = api("POST", f"{base}/{uid}/media_publish", {"creation_id": cid, "access_token": token})
    return pub["id"]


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

    now = dt.datetime.now(dt.timezone.utc)
    nxt = state["next_page"]
    cfg["total_pages"] = total_pages(cfg)
    last = state.get("last_posted_at")
    due = True
    if last:
        elapsed = now - dt.datetime.fromisoformat(last)
        due = elapsed >= dt.timedelta(days=cfg["interval_days"]) - dt.timedelta(hours=cfg.get("slack_hours", 6))

    if args.status:
        print(f"Next page: {nxt} of {cfg['total_pages']}")
        print(f"Last posted: {last or 'never'}  (interval {cfg['interval_days']} days, due now: {due})")
        print(f"Pages posted: {len(state['posted'])}")
        print(f"Next image URL: {page_url(cfg, nxt)}")
        return

    total = total_pages(cfg)
    cfg["total_pages"] = total
    if nxt > total:
        nxt = 1
        state["next_page"] = 1
        state["cycle"] = state.get("cycle", 1) + 1
        log(f"Reached the end of the book; starting cycle {state['cycle']} at page 1")
    if not due and not args.force:
        log(f"Not due yet (last post {last}, interval {cfg['interval_days']}d). Nothing to do.")
        return

    env = load_env()
    if not args.dry_run and not (env.get("IG_ACCESS_TOKEN") and env.get("IG_USER_ID")):
        sys.exit("Set IG_ACCESS_TOKEN and IG_USER_ID in .env (see SETUP.md)")

    if args.dry_run:
        log(f"[dry-run] would post page {nxt}: {page_url(cfg, nxt)}")
        log(f"[dry-run] caption: {caption_for(cfg, nxt)!r}")
        env.setdefault("IG_ACCESS_TOKEN", "")
        maybe_refresh_token(cfg, env, state, True)
        return

    token = maybe_refresh_token(cfg, env, state, False)
    log(f"Using host {cfg.get('graph_host', 'graph.instagram.com')}, token starts {token[:4]!r}, "
        f"length {len(token)}, user id length {len(env['IG_USER_ID'])}")
    try:
        media_id = publish(cfg, env, token, nxt)
    except RuntimeError as e:
        log(f"ERROR posting page {nxt}: {e}")
        sys.exit(1)

    state["posted"].append({"page": nxt, "media_id": media_id, "at": now.isoformat(), "cycle": state.get("cycle", 1)})
    state["last_posted_at"] = now.isoformat()
    state["next_page"] = nxt + 1
    save_json(STATE_PATH, state)
    log(f"Posted page {nxt} (media id {media_id})")


if __name__ == "__main__":
    main()
