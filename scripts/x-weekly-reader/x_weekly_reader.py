#!/usr/bin/env python3
"""Weekly reader for a few public X accounts (app-only Bearer Token, pay-per-use).

Cost control:
- User IDs are resolved once and cached in ids.json (User: Read is billed per user).
- Each run only asks for posts newer than the last successful run (start_time).
- MAX_POSTS_PER_RUN caps how many posts a single run may fetch.

Storage:
- Posts are upserted into Postgres (database x_reader inside an existing container,
  so the nightly pg_dumpall backup to the NAS covers it). A JSONL copy stays on disk.
- Images (and video/GIF previews) are downloaded from X's CDN, which is not billed.

Env:
  X_BEARER_TOKEN      required
  X_DATA_DIR          optional, default: ./data next to this script
  X_MAX_POSTS_PER_RUN optional, default: 300
  X_INCLUDE_REPLIES   optional, "1" to include replies (default: excluded)
  X_PG_CONTAINER      optional, default: media_tracker_db
  X_PG_DB             optional, default: x_reader

Flags:
  --since 2026-12-05T00:00:00Z   re-read from that time (upserts, no duplicates)
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API = "https://api.x.com/2"
USERNAMES = ["rauchg", "goncy", "evilrabbit_", "vercel"]
FIRST_RUN_LOOKBACK = timedelta(days=7)

DATA_DIR = Path(os.environ.get("X_DATA_DIR", Path(__file__).resolve().parent / "data"))
IDS_FILE = DATA_DIR / "ids.json"
STATE_FILE = DATA_DIR / "state.json"
MEDIA_DIR = DATA_DIR / "media"
MAX_POSTS_PER_RUN = int(os.environ.get("X_MAX_POSTS_PER_RUN", "300"))
INCLUDE_REPLIES = os.environ.get("X_INCLUDE_REPLIES") == "1"
PG_CONTAINER = os.environ.get("X_PG_CONTAINER", "media_tracker_db")
PG_DB = os.environ.get("X_PG_DB", "x_reader")

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
  id          bigint PRIMARY KEY,
  username    text        NOT NULL,
  created_at  timestamptz NOT NULL,
  text        text        NOT NULL,
  url         text        NOT NULL,
  metrics     jsonb,
  media       jsonb       NOT NULL DEFAULT '[]',
  raw         jsonb       NOT NULL,
  fetched_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS posts_username_created_idx ON posts (username, created_at DESC);
"""

# Loads JSON lines through COPY (csv with quote/delimiter chars JSON never contains),
# then upserts, so arbitrary post text never has to be escaped into SQL.
UPSERT = """
CREATE TEMP TABLE incoming (doc jsonb);
COPY incoming (doc) FROM STDIN WITH (FORMAT csv, QUOTE e'\\x01', DELIMITER e'\\x02');
{rows}
\\.
INSERT INTO posts (id, username, created_at, text, url, metrics, media, raw)
SELECT (doc->>'id')::bigint, doc->>'username', (doc->>'created_at')::timestamptz,
       doc->>'full_text', doc->>'url', doc->'public_metrics',
       COALESCE(doc->'media', '[]'::jsonb), doc
FROM incoming
ON CONFLICT (id) DO UPDATE SET
  text = EXCLUDED.text, metrics = EXCLUDED.metrics, media = EXCLUDED.media,
  raw = EXCLUDED.raw, fetched_at = now();
"""


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get(path: str, params: dict) -> dict:
    token = os.environ.get("X_BEARER_TOKEN")
    if not token:
        sys.exit("X_BEARER_TOKEN is not set")
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")[:500]
        hint = {
            401: "token invalid or revoked",
            402: "out of credits or spend limit reached",
            429: "rate limited, try again later",
        }.get(e.code, "")
        sys.exit(f"HTTP {e.code} on {path} {hint}\n{body}")


def load_json(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def write_json(path: Path, data) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    tmp.replace(path)


def psql(sql: str, db: str) -> str:
    result = subprocess.run(
        ["docker", "exec", "-i", PG_CONTAINER, "psql", "-U", "postgres", "-d", db,
         "-v", "ON_ERROR_STOP=1", "-qAt", "-f", "-"],
        input=sql, capture_output=True, text=True,
    )
    if result.returncode != 0:
        sys.exit(f"psql failed on {PG_CONTAINER}/{db}:\n{result.stderr.strip()}")
    return result.stdout


def ensure_db() -> None:
    exists = psql(f"SELECT 1 FROM pg_database WHERE datname = '{PG_DB}';", "postgres").strip()
    if not exists:
        psql(f'CREATE DATABASE "{PG_DB}";', "postgres")
    psql(SCHEMA, PG_DB)


def save_to_db(posts: list) -> None:
    if posts:
        rows = "\n".join(json.dumps(p, ensure_ascii=False) for p in posts)
        psql(UPSERT.format(rows=rows), PG_DB)


def resolve_ids() -> dict:
    """Return {username: id}; calls the API only for usernames not cached yet."""
    ids = load_json(IDS_FILE, {})
    missing = [u for u in USERNAMES if u not in ids]
    if missing:
        resp = get("/users/by", {"usernames": ",".join(missing)})
        for user in resp.get("data", []):
            ids[user["username"].lower()] = user["id"]
        for err in resp.get("errors", []):
            print(f"warning: {err.get('detail', err)}", file=sys.stderr)
        write_json(IDS_FILE, ids)
    return {u: ids[u] for u in USERNAMES if u in ids}


def fetch_posts(user_id: str, start_time: str, budget: int) -> list:
    params = {
        "start_time": start_time,
        "exclude": "retweets" if INCLUDE_REPLIES else "retweets,replies",
        "tweet.fields": "created_at,public_metrics,conversation_id,note_tweet,attachments",
        "expansions": "attachments.media_keys",
        "media.fields": "type,url,preview_image_url,alt_text,width,height",
    }
    posts = []
    while budget - len(posts) > 0:
        params["max_results"] = max(5, min(100, budget - len(posts)))
        resp = get(f"/users/{user_id}/tweets", params)
        media_by_key = {m["media_key"]: m for m in resp.get("includes", {}).get("media", [])}
        for post in resp.get("data", []):
            keys = post.get("attachments", {}).get("media_keys", [])
            post["media"] = [media_by_key[k] for k in keys if k in media_by_key]
            post["full_text"] = post.get("note_tweet", {}).get("text") or post["text"]
            posts.append(post)
        token = resp.get("meta", {}).get("next_token")
        if not token:
            break
        params["pagination_token"] = token
    return posts


def download_media(post: dict) -> int:
    """Best effort: photos, plus the preview frame of videos/GIFs. CDN, not billed."""
    saved = 0
    for i, m in enumerate(post.get("media", [])):
        src = m.get("url") or m.get("preview_image_url")
        if not src:
            continue
        dest = MEDIA_DIR / post["username"] / f"{post['id']}_{i}{Path(urllib.parse.urlparse(src).path).suffix or '.jpg'}"
        if dest.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            with urllib.request.urlopen(src, timeout=30) as resp:
                dest.write_bytes(resp.read())
            m["local_path"] = str(dest)
            saved += 1
        except (urllib.error.URLError, OSError) as e:
            print(f"warning: media {src}: {e}", file=sys.stderr)
    return saved


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--since", help="ISO time to read from, e.g. 2026-12-05T00:00:00Z")
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ensure_db()
    now = datetime.now(timezone.utc)
    state = load_json(STATE_FILE, {})
    start_time = args.since or state.get("last_run") or iso(now - FIRST_RUN_LOOKBACK)

    ids = resolve_ids()
    remaining = MAX_POSTS_PER_RUN
    all_posts = []
    for username, user_id in ids.items():
        if remaining <= 0:
            print(f"cap of {MAX_POSTS_PER_RUN} posts reached, skipping @{username}", file=sys.stderr)
            continue
        posts = fetch_posts(user_id, start_time, remaining)
        remaining -= len(posts)
        for post in posts:
            post["username"] = username
            post["url"] = f"https://x.com/{username}/status/{post['id']}"
        all_posts.extend(posts)
        print(f"@{username}: {len(posts)} posts")

    images = sum(download_media(p) for p in all_posts)
    save_to_db(all_posts)

    out_file = DATA_DIR / f"posts-{now:%Y-%m-%d}.jsonl"
    with out_file.open("a") as out:
        for post in all_posts:
            out.write(json.dumps(post, ensure_ascii=False) + "\n")

    if not args.since:
        write_json(STATE_FILE, {"last_run": iso(now)})
    print(f"total: {len(all_posts)} posts (~${len(all_posts) * 0.005:.2f}), {images} images, "
          f"since {start_time} -> {PG_CONTAINER}/{PG_DB}.posts + {out_file}")


if __name__ == "__main__":
    main()
