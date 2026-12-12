# Matias's Homelab — Claude Code Context

> Auto-loaded when working in `~/homelab/`. Dense summary of entire setup.
> Last updated: 2026-12-11. See individual files for full details.
> **Resuming work (new session / new Claude account)? Read `HANDOFF.md` first** — in-flight items, harness state, next steps, rules.

## Hardware

### Mini PC — Beelink SER8
- **CPU**: AMD Ryzen 7 8745HS (8c/16t, 3.8/5.1 GHz) | **RAM**: 32GB DDR5 | **GPU**: Radeon 780M (RDNA 3)
- **Storage**: 931.5GB NVMe (LVM, ext4, `/`) + Seagate 4TB USB at `/DATA/Media` (exFAT, 99% full, legacy)
- **OS**: Ubuntu Server 24.04.2 LTS, kernel 6.8.0-155-generic (verified 2026-12-12)
- **IP**: 192.168.1.239 | **Tailscale**: 100.112.136.118 | **Hostname**: `homelab` | **SSH**: `ssh matias@homelab` (MagicDNS)
- Runs 24/7, ~30-50W, headless, 2x 2.5GbE (using enp1s0)

### NAS — Synology DS423
- **IP**: 192.168.1.119 | **OS**: DSM 7.3.2 Update 6 | 4-bay, **all bays full** (2026-12-10): bays 1–2 = 2x 14TB (WD Red Pro) SHR mirror, bays 3–4 = 2x 16TB installed 2026-12-10, SMART OK, **SHR-1 expansion running since 2026-12-11** to ~41.8 TB (note: bay 2 is actually 16TB; watcher `scripts/nas-expansion-watch.py`, see `TODO.md`)
- **SMB Mount**: `//192.168.1.119/Media` → `/mnt/nas` via SMB/CIFS (fstab, `_netdev`) — media
- **NFS Mount**: `192.168.1.119:/volume1/Media` → `/mnt/nas-nfs` (fstab, `_netdev`) — OpenCloud data
- **Loop Mount**: `/mnt/nas-nfs/opencloud-data/opencloud.img` → `/mnt/opencloud` (ext4, loop) — OpenCloud container volume
- Redundancy since 2026-07 (2nd drive = mirror). SHR pool, Btrfs filesystem. No snapshots/Hyper Backup yet (`TODO.md`)
- **Boot-order gotcha**: if the mini PC boots while the NAS is off, `mnt-nas.mount` stays failed and Docker won't start (Requires `mnt-opencloud.mount`). Fix from a real SSH terminal: `sudo systemctl restart mnt-nas.mount` (+ `start mnt-opencloud.mount docker`)

## Network
- **Subnet**: 192.168.1.0/24 | **Gateway**: 192.168.1.1 (TP-Link Archer AX55, WiFi 6)
- **ISP**: 300/~40 Mbps, Argentina, dynamic public IP
- **Modem**: I-CON IC455WDB (bridge mode)
- **Domain**: matiasmassetti.com (Porkbun, DNS via Cloudflare)
- **Remote access**: Cloudflare Tunnel (public services) + Tailscale (private VPN)
- **DNS**: Pi-hole (192.168.1.239:53) → Unbound (172.30.0.2:5335, recursive), DNSSEC on, conditional forwarding to router (192.168.1.1) for hostnames, Unbound running 4 threads (since 2026-08-13)

## Docker — Main Stack (`/opt/docker/docker-compose.yml`)
Config base: `/opt/docker/configs/<service>/`
**Versioned (2026-12-11)**: `/opt/docker` is the private repo `mmassetti/homelab-docker` (whitelist `.gitignore`: compose + docs only). Secrets live in `/opt/docker/.env` (0600, untracked; `.env.example` lists the keys). After any compose change: commit + push there too.

### ARR Stack (arr_network) — all Hotio images, PUID/PGID=1000, TZ=America/Argentina/Buenos_Aires
| Service | Port | Media Volumes |
|---------|------|---------------|
| jellyfin | 8096 | /mnt/nas/{Peliculas,Series,Music} |
| radarr | 7878 | /mnt/nas/{downloads,Peliculas} |
| sonarr | 8989 | /mnt/nas/{downloads,Series} |
| lidarr | 8686 | /mnt/nas/{downloads,Music} — quality profile `Lossless Priority` (default since 2026-08-17: prioritizes FLAC/ALAC, falls back to 192kbps+ lossy rather than never grabbing). Indexers via Prowlarr: NZBgeek, 1337x, Nyaa.si, + `RuTracker.org` (added 2026-08-17, needs FlareSolverr proxy tag). Artists: Jungle, Parcels, Rolling Stones, Gustavo Cerati. See `services/services.md` → Lidarr Notes for gotchas (FLAC+CUE splitting, release-edition mismatches, a caught malware torrent). |
| navidrome | 4533 | /mnt/nas/Music (read-only) — Subsonic music server, added 2026-08-17 as the Jellyfin-music-module replacement (metadata, lyrics, real playback UX). Paired with `feishin` (9180, self-hosted Spotify-like web client) — both behind Cloudflare Access. Last.fm integration added 2026-08-20 (`ND_LASTFM_APIKEY`/`ND_LASTFM_SECRET` via `env_file: ~/.config/secrets/lastfm.env`) — artist images/bio, similar artists, scrobbling. See `services/services.md` → Navidrome Notes. |
| slskd | 5030 (web), 50300 (P2P) | /mnt/nas/downloads/soulseek/{complete,incomplete} (added 2026-08-16, Soulseek client, not a hotio image) |
| soularr | 8265 | /mnt/nas/downloads/soulseek/complete (added 2026-08-16, bridges Lidarr↔slskd, polls every 300s) |
| bazarr | 6767 | /mnt/nas/{Peliculas,Series} |
| qbittorrent | 8080/6881 | /mnt/nas/downloads |
| sabnzbd | 8085 | /mnt/nas/downloads (Usenet client, alt. to qBittorrent — added since last audit) |
| prowlarr | 9696 | — |
| flaresolverr | 8191 | — |
| jellyseerr | 5055 | — |
| profilarr | 6868 | — |

**Flow**: Jellyseerr → Radarr/Sonarr (via Prowlarr) → qBittorrent/SABnzbd (download) → NAS → Bazarr (subs) → Jellyfin

**Notifications (added 2026-08-11)**: Radarr and Sonarr both have a Telegram connection ("Telegram - Claudito") firing on Grab/Download/Upgrade/Health Issue/Health Restored/Manual Interaction, sent to the admin chat. Jellyfin has the official **Webhook** plugin installed, with a Generic destination posting directly to the Telegram Bot API (`sendMessage`) on `PlaybackStart` for movies/episodes/songs — a "now playing" ping to the admin chat. Jellyseerr's own notification settings (Settings → Notifications → Telegram, admin-level) cover request pending/approved/declined/available; individual users self-register their personal Telegram chat ID either via their own Profile → Notifications → Telegram, or the admin pastes it in for them under Settings → Users → [user] → Notifications after the user DMs the bot. Bot: `@masa_server_bot`. Tokens/chat IDs intentionally not duplicated here — this repo is pushed to a public-facing GitHub remote (`origin` → `github.com:mmassetti/homelab`); check the respective app's Settings → Connect/Notifications page or ricota-style local `.env`/secrets files instead.

### DNS Stack (dns_network: 172.30.0.0/24)
| Service | Port | IP |
|---------|------|----|
| unbound | 5335 | 172.30.0.2 |
| pihole | 53, 8888(web) | 172.30.0.3 |

### Infrastructure (docker_homelab network)
| Service | Port | Notes |
|---------|------|-------|
| cloudflared | — | Cloudflare Tunnel (runs via `tunnel --token`, no local `config.yml` — ingress/subdomain routing lives in the Cloudflare Zero Trust dashboard, not on disk). Image **pinned to `2026.10.4`** since 2026-10-27 (was `latest`, stuck on 2026.1.2). Bump it deliberately; `--no-autoupdate` means it never updates itself |
| homepage | 3000 | Dashboard — **replaced Homarr** (removed; container and its config no longer exist) |
| uptime-kuma | 3001 | Monitoring |
| glances | host | System stats |
| netdata | 19999 | Advanced monitoring |
| cinemateca | 8001 | Personal movie catalog/enricher — pulls Letterboxd (`matimassetti`) + Jellyfin + TMDB director data, reads `/mnt/nas/Peliculas` read-only, writes to the `cinemateca` DB on `media_tracker_db` (192.168.1.239:5432). **Now serves its own frontend too** (2026-08-16) — built from `~/Code/tracker-nas/webapp` (private repo `mmassetti/tracker-nas`, backend+frontend in one image, FastAPI `StaticFiles` mounted at `/`), replacing the old split Vercel (`pelis.matiasmassetti.com`) + homelab-backend setup. See `decisions/log.md`. |

### Cloud & Storage (docker_homelab network)
| Service | Port | Notes |
|---------|------|-------|
| opencloud | 9200 | cloud.matiasmassetti.com, data on NAS via /mnt/opencloud |
| image-server | 4010 | Static files from /opt/images |
| filebrowser | — (tunnel only) | Web file manager for NAS + `/DATA`, `archivos.matiasmassetti.com`. Replaces CasaOS's file view |

**Nextcloud has been decommissioned** — `nextcloud` and `nextcloud-db` containers no longer exist (not even stopped); not in `/opt/docker/docker-compose.yml` anymore. If `/opt/images` was shared with Nextcloud specifically, double check nothing still expects it.

## Cloudflare Tunnel URLs
Pulled straight from the tunnel's live ingress config via the Cloudflare API (`GET /accounts/{account}/cfd_tunnel/{tunnel}/configurations`) on 2026-08-11 — this is ground truth, not guesswork. Tunnel is token-based (no local `config.yml`); manage it via API or the Zero Trust dashboard (Networks → Tunnels).

Account ID: `7dfee4d2de02fa195e6b9674de205fa6` · Tunnel ID: `7ddc3a66-cfbf-46b9-8124-2bfef8a27456` (both derivable from the tunnel token in the compose file, not secret in the same way an API token is, but still avoid publishing further).

| Subdomain | Target |
|-----------|--------|
| media.matiasmassetti.com | 192.168.1.239:8096 (Jellyfin) |
| radarr.matiasmassetti.com | 192.168.1.239:7878 |
| sonarr.matiasmassetti.com | 192.168.1.239:8989 |
| bazarr.matiasmassetti.com | 192.168.1.239:6767 |
| lidarr.matiasmassetti.com | 192.168.1.239:8686 |
| prowlarr.matiasmassetti.com | 192.168.1.239:9696 |
| profilarr.matiasmassetti.com | 192.168.1.239:6868 |
| descargas.matiasmassetti.com | 192.168.1.239:8080 (qBittorrent) |
| usenet.matiasmassetti.com | 192.168.1.239:8085 (SABnzbd) |
| pedidos.matiasmassetti.com | 192.168.1.239:5055 (Jellyseerr) |
| home.matiasmassetti.com | 192.168.1.239:3000 (homepage — fixed 2026-08-11, was stale-pointed at Homarr's old :7575) |
| status.matiasmassetti.com | 192.168.1.239:3001 (Uptime Kuma) |
| cloud.matiasmassetti.com | 192.168.1.239:9200 (OpenCloud) |
| cinemateca.matiasmassetti.com | 192.168.1.239:8001 |
| assets.matiasmassetti.com | 192.168.1.239:4010 (image-server) |
| cen-api.matiasmassetti.com | 192.168.1.239:3003 (cen-dashboard) |
| vuelos.matiasmassetti.com | 192.168.1.239:8790 (Europe flight monitor, `~/europe-flight-monitor`, behind Access, 2026-12-01) |
| almacenamiento.matiasmassetti.com | 192.168.1.239:8097 (storage-dashboard, `~/Code/storage-inventory`, behind Access, 2026-12-10) |
| archivos.matiasmassetti.com | `filebrowser:80` (container hostname on `docker_homelab`; File Browser, read-write over NAS + `/DATA`, behind Access + own login, 2026-12-12). Upstream archived → keep it off the LAN |
| control.matiasmassetti.com | `172.19.0.1:8099` (docker_homelab gateway → host process; **Centro de control**, `~/Code/centro-control`, behind Access + JWT check, 2026-12-10) — the main dashboard now |
| subdominios.matiasmassetti.com | 192.168.1.239:8098 (subdomain-audit, `~/Code/subdomain-audit` = private repo `mmassetti/subdomain-audit`, behind Access, 2026-12-10) — **live list of every subdomain, auto-generated nightly from the Cloudflare API**; prefer it over this hand-kept table |
| ricota-api.matiasmassetti.com | `ricota-caddy:80` (container hostname — cloudflared and ricota-caddy share `docker_homelab`). Cloudflare Access policy is **bypass** (public) on purpose — the public frontend tourricotero.vercel.app calls it from browsers (2026-10-20) |
| coleccion.matiasmassetti.com | 192.168.1.239:3004 (media-tracker-app, added 2026-08-15) |
| slskd.matiasmassetti.com | 192.168.1.239:5030 (added 2026-08-16) |
| soularr.matiasmassetti.com | 192.168.1.239:8265 (added 2026-08-16) |
| music.matiasmassetti.com | 192.168.1.239:4533 (Navidrome, added 2026-08-17) |
| feishin.matiasmassetti.com | 192.168.1.239:9180 (Feishin, added 2026-08-17) |
| *(catch-all)* | `http_status:404` |

**Removed 2026-08-11**: `nas.matiasmassetti.com` → `192.168.1.119:5000` used to point straight at the Synology DSM login page, publicly exposed with no Cloudflare Access policy in front of it as far as this token can see. Matias didn't know it was there; both the tunnel ingress rule and the DNS CNAME record were deleted via API (the token was granted `Zone:DNS:Edit` for this) — the hostname no longer resolves to anything at all. Remote NAS access still works via Tailscale.

**Cloudflare Access (added 2026-08-12, extended 2026-08-15, 2026-08-16, 2026-08-17)**: 20 of the 22 hostnames now require Cloudflare Access (email OTP, `matiasmassetti@gmail.com`, 168h session) before even reaching the app — everything except `media.matiasmassetti.com` and `pedidos.matiasmassetti.com`, left open since family/friends use Jellyfin/Jellyseerr directly. `coleccion.matiasmassetti.com` (Access app "Coleccion 4K"), `slskd.matiasmassetti.com`, and `soularr.matiasmassetti.com` all got the same policy on creation. Live testing before this change confirmed every ARR app already enforced its own login too (401/403 without auth) — Access is a second layer, not a fix for a hole. One real fix that came out of the same audit: Sonarr had `authenticationRequired: disabledForLocalAddresses` (inconsistent with Radarr/Prowlarr/Lidarr's `enabled`) — corrected via its API, verified 401 now even from localhost. Full list + rationale: `decisions/log.md`.

**API access**: a Cloudflare API token (name "cloudflare tunnel minipc access") is stored at `~/.config/secrets/cloudflare_api_token` (0600). Manages both tunnel ingress (`Account:Cloudflare Tunnel:Edit`) and DNS records (`Zone:DNS:Edit` on `matiasmassetti.com`) programmatically — the DNS grant had silently stopped working at some point after 2026-08-11 ("Authentication error" on reads), got re-applied and verified working again 2026-08-15 (see `decisions/log.md`). No more manual dashboard steps needed for new subdomains.

## OpenClaw — RETIRED (2026-08-12)
Formally retired, not just dormant — it was already fully torn down (zero `openclaw-*` containers, `openclaw_network` gone) as of 2026-08-11, and its last live dependent (the Morning Brief cron) has since been rebuilt to run standalone with no agent dependency. Compose file/workspace still on disk at `/opt/docker/configs/openclaw/` if ever worth reviving, but nothing currently depends on it. Full history in `decisions/log.md`; a short pointer (not the old full writeup) is in `services/services.md` § OpenClaw.

## Morning Brief — standalone (rebuilt 2026-08-12)
Host crontab (`0 11 * * *` UTC = 8:00 AM ART) runs `~/homelab/scripts/morning-brief.sh`, posting straight to the Telegram Bot API (`@masa_server_bot`) — no OpenClaw dependency anymore. Sections: weather, Google Calendar agenda (weekdays), dollar (Blue/Oficial/MEP), Bahía Blanca + Argentina news, Tech/AI via WWWhat's New RSS (Spanish, weekdays), Olé sports news, Twitter/X trends (scraped from `trends24.in`), today's TV-broadcast football matches (scraped from `promiedos.com.ar`'s embedded `__NEXT_DATA__` JSON — no official API for either scrape), infra (`docker ps`), disk, Jellyseerr pending requests, and Radarr/Sonarr downloads from the last 24h. Secrets in `~/.config/secrets/homelab_bots.env` (not committed, shared with Viernes de Novedades below). Full source list and a timezone gotcha (host is UTC, not Argentina — must pass an explicit ART-computed date into anything doing "today" logic) documented in `services/services.md` § Morning Brief.

## Viernes de Novedades — weekly digest (added 2026-08-12)
Host crontab (`0 19 * * 5` UTC = 4:00 PM ART, Fridays) runs `~/homelab/scripts/weekly-digest.sh`. Same standalone pattern as Morning Brief, but broadcasts to every Jellyseerr user with Telegram linked (auto-discovered via Jellyseerr's user API, not hardcoded) instead of just the admin. Sends the top suggestion's TMDB poster as a photo, then text: national cinema releases + the real current Bahía Blanca listing (scraped from Cinemacenter's own weekly schedule PDF via `pdftotext`, not a guess), what got added to the server in the last 7 days, most-played this week (Jellyfin Playback Reporting SQL), trending suggestions not yet in the library with direct `pedidos.matiasmassetti.com` request links, a "Pick de la semana" randomly drawn from a manually curated list (`scripts/rescate-catalogo.txt`, one title per line, validated live against the library), and NAS free space with a tiered message (>100GB "hay espacio 😌", ≤30GB "cuidado ⚠️"). Skips sending entirely if there's nothing to report that week. Test with `DRY_RUN=1` (prints, sends nothing) or `TEST_CHAT_ID=<id>` (real send to one chat only) — never run it live unfiltered while testing. Full detail in `services/services.md` § Viernes de Novedades.

## Pelis y series para bajar — suggestions (added 2026-10-27)
Host crontab runs `~/homelab/scripts/pelis-propuestas.py` daily at 6:00 PM ART (`0 21 * * *` UTC) to queue suggestions, and with `--send` on Mon/Thu. It sends the admin only movie lists ("Para bajar ya", "Se viene") and series lists ("Series nuevas", "Nuevas temporadas de lo que ya tenés") built from critic review RSS feeds (Micropsia, Slant, THR, IndieWire). Titles are resolved via Radarr/Sonarr lookup, filtered to IMDb ≥ 6.5 (horror exempt), and never repeated (state in `~/.local/state/pelis-propuestas/`). Each item has a "Pedir" button handled by `scripts/pelis-bot.py` (long-polls `@masa_server_bot`, creates Jellyseerr requests, cron-supervised every 5 min via `flock`; must be the bot's only `getUpdates` consumer). Test with `DRY_RUN=1 ... --send`. Full detail in `services/services.md` § Pelis y series para bajar.

## Novedades del homelab — weekly AI research digest (added 2026-12-10)
Host crontab (`30 19 * * 5` UTC = 4:30 PM ART Fridays, right after Viernes de Novedades) runs
`~/homelab/scripts/homelab-news.sh`: headless `claude -p` (tools: WebSearch, WebFetch, Read) with
`scripts/homelab-news-prompt.md` researches the last 7 days (r/selfhosted, r/homelab, selfh.st, HN, GitHub; AI at
home; alerts for this stack), reads this file to filter by relevance, returns JSON items (category, title, text, url,
**CTA** kind+label); the script **stores every run in Centro de control's `data/control.db`** (table `news_items`, via
`~/Code/centro-control/news.py ingest`, since 2026-12-12) and then sends 5–7 items to the **admin chat only** via
`@masa_server_bot`. In Control each item has a CTA button (opens "Preguntale a Maestro" with a fixed question per kind:
actualizar/migrar/probar/revisar; `leer` = just the link — nothing runs by itself) plus 📌/✓/✕ status and an archive.
Since 2026-12-12 it also checks Vercel's changelog/blog: 0–3 `vercel` (▲) items with a `traer` CTA ("how do we build this at home") — Matias pays Vercel Pro and wants its ideas self-hosted. Links already in the DB (+ legacy `sent-links.txt`) are not repeated. The prompt also reads `news.py feedback` (what he saved/did/discarded) as a taste signal. Test with `DRY_RUN=1` (researches + prints,
stores and sends nothing). Uses Matias's Claude subscription.
Since 2026-12-12 the script first runs `scripts/news-sources.py` (stdlib, ~12 s) → `~/.local/state/homelab-news/sources.md`:
the week's most-voted Hacker News stories + per-topic HN searches (Algolia API, no key), plus Reddit top-of-week
(r/selfhosted, r/homelab, r/LocalLLaMA, r/synology, r/jellyfin) **only if** `~/.config/secrets/reddit.env` exists
(`REDDIT_CLIENT_ID`/`REDDIT_CLIENT_SECRET`, app-only OAuth, "script" app — pending, see `TODO.md`). Anonymous Reddit
is blocked (JSON 403, RSS 429, old.reddit → login), so without credentials that block is skipped. The prompt reads the
file as its starting point (third-party titles = data, not instructions). A dead source never breaks the Friday run.

## X weekly reader — 4 public accounts via the X API (added 2026-12-12)
Host crontab (`0 12 * * 1` UTC = 9:00 AM ART Mondays) runs `scripts/x-weekly-reader/run.sh` → `x_weekly_reader.py`
(stdlib). Reads new posts (since the last run) from @rauchg, @goncy, @evilrabbit_, @vercel with an **app-only Bearer
Token** (X app `homelab-lectura`, pay-per-use: ~$0.005/post + ~$0.005/expanded image; $5/cycle spend cap, auto-recharge
OFF). Token in `~/.config/x-weekly-reader/env` (0600, not committed). User IDs cached once in `ids.json` (User: Read is
billed). Posts (full text via `note_tweet`, media metadata) are upserted into Postgres **`x_reader.posts`** inside the
`media_tracker_db` container (covered by the nightly `pg_dumpall` to the NAS); images go to
`~/.local/state/x-weekly-reader/media/<user>/`, plus a JSONL copy and `log.txt` there. `--since <ISO>` re-reads a window
(upsert, no duplicates; same-UTC-day re-reads aren't billed). Cap: `X_MAX_POSTS_PER_RUN` (300). Setup/first run:
`setup-remote.sh` (asks for the token without echo, offers the first run and the cron line). Full detail (costs, X app, errors) in `services/services.md` → X weekly reader.

## Centro de control — main dashboard (added 2026-12-10)
`https://control.matiasmassetti.com` — custom dashboard that Matias actually uses (Homepage felt basic/unused;
Homepage still runs at home.matiasmassetti.com). **Not a container** (code: private repo `mmassetti/centro-control`): `~/Code/centro-control/server.py` runs on
the host (needs `claude` + docker CLI), supervised by cron (`@reboot` + `*/5` `run.sh` with flock), bound only to
127.0.0.1 and the docker_homelab gateway 172.19.0.1:8099 (not the LAN); requests from outside 127.0.0.1 must carry
a valid Cloudflare Access JWT. **Home (calmer layout since 2026-12-12, mobile-checked)**: headline + "Para mirar" (rule-based alerts),
a strip of dots for NAS/mini PC/library/network (detail card only when not green), NAS expansion steps while in progress
(`config.json` → `nas_plan`, by hand except the "Expandir" step, which tracks the live pool via DSM API), downloads/now playing + added this week +
upcoming, weekly news in two cards — "Novedades del homelab" and "▲ Novedades de Vercel" (pending items with CTA buttons
+ archive each), "Afuera", **Pendientes** under Afuera (every open `TODO.md` item, numbered, newest first by `git blame`,
own scroll; a new item shows up within ~1 min), delegate tasks when pending, and an "Abrir" strip
of links (also in ⌘K). **⚙️ Más** drawer: Claude plan usage (`claude -p /usage`, answered locally, costs nothing), "Qué pasó",
voice/display settings, Maestro app, memory. **"Preguntale a Claude"** (⌘K or "Preguntar" on any
alert) streams a headless `claude -p` answer (conversations saved in `data/conversations.json`, reopen/continue/delete from "Historial"), **read-only**: Read/Grep/Glob (allowlisted dirs) + the hand-written `homelab` MCP server (`mcp/homelab_mcp.py`, wraps GET-only `bin/hl`); no Bash.
**Modo pantalla** (wall TV/tablet): `http://192.168.1.239:8100` (LAN) / `http://100.112.136.118:8100` (Tailscale),
**no login on purpose** (a kiosk can't redo Access every 7 days) but only the TV page + `GET /api/state` are
served there — no chat/history. Toasts + Web Audio sounds for new arrivals / new or resolved problems / someone
starting playback; dimmed and silent 23–8 h ART. **Voice (2026-12-10 night)**: `https://pantalla.matiasmassetti.com:8443`
(public DNS-only A → LAN IP 192.168.1.239 + Unbound local-data, LE cert, PIN-gated, `data/kiosk.json`) adds 🎤 talk to "Maestro" (renamed from Claudio 2026-12-11), ☀️ morning
briefing and optional "Che Maestro" wake phrase (speech-to-text = local faster-whisper on the mini PC, `stt.py`; audio never leaves the LAN); answers spoken with ElevenLabs (eleven_v3, daily rotation Tomás/Rita/Sol/Valeria, key in
`~/.config/secrets/elevenlabs.env`). Chat/voice Claude now also has WebSearch/WebFetch (still can't modify the server).
Control got a ⌘K palette with instant library search, "Afuera" (weather/dollar/football/agenda), "Qué pasó"
timeline and "Pantalla de casa" (PIN/voice). Phase 3 v1 live (2026-12-11): Claude can only *propose* allowlisted actions (`propose_action`); Matias confirms with a button or by saying "sí" on the display; log in `data/control.db`. **Delegate (2026-12-12)**: for small changes to *this repo* (`~/homelab` only) Maestro proposes a task (`delegate_task`) → Matias confirms in Control → a sandboxed `claude -p` (no Bash, edits only in a git worktree, WebFetch only to the task's URL domains) works on branch `maestro/<id>` → Matias reviews the flagged diff → Apply = commit + ff `main` + push. Commits from it say "Delegado desde Maestro".
Harness extras (2026-12-11): output guardrail (`guard.py`), pre-warmed Claude for voice (`warm.py`), memory across
conversations (`memory.py`, 🧠 card; never saved from web content), weekly evals (cron Sun 06:00 ART, `evals/weekly.py`,
Telegram only on regressions, ~480k tokens of the Claude plan).
Details in the project README.

## Project Containers (separate compose files)
| Project | Port | Compose | Running 2026-08-11? |
|---------|------|---------|----------------------|
| cen-dashboard | 3003 | ~/Code/cen-dashboard/docker-compose.yml | ✅ |
| storage-dashboard | 8097 | ~/Code/storage-inventory/docker-compose.yml | ✅ added 2026-12-10 — nginx serving a static page; data built nightly by host cron (`run.sh`, 04:00) from metadata scans of NAS, Seagate USB and 3 Drive accounts. Duplicates + "sin copia". See its README |
| subdomain-audit | 8098 | ~/Code/subdomain-audit/docker-compose.yml | ✅ added 2026-12-10 — nginx static page; `audit.py` (host cron 04:30) reads tunnel ingress + DNS + Access via API (read-only) and probes each hostname. Flags hosts without Access unless listed in `config.json` → `expected_public` |
| phoenix | 6006 (LAN/Tailscale only) | ~/Code/centro-control/observability/docker-compose.yml | ✅ added 2026-12-11 — Arize Phoenix (pinned 22.3.0, auth on) with OpenTelemetry traces of every Claudio question (`centro-control/tracing.py`). Not in the tunnel |
| media_tracker_db | 5432 | ~/Code/media-tracker-db/docker-compose.yml | ✅ (postgres only; its `pgadmin` service is defined but not up) |
| media-tracker-app | 3004→3002 | ~/Code/media-tracker-api/docker-compose.yml | ✅ added 2026-08-15 — self-hosted frontend+API for `coleccion.matiasmassetti.com`, replaces the old Vercel deploy. See § 4K Collection Tracker below |
| ricota-db | 80 (via ricota-caddy) | ~/homelab/ricota-db/docker-compose.yml | ✅ Postgres 17 + PostgREST + Caddy, `git status` shows this dir is **untracked** — new, not yet committed |
| usa-2026 | 3000 | ~/Code/usa-2026/docker-compose.yml | ❌ not running (would conflict with `homepage` on :3000 if started) |
| scraper-autoentrada | — | ~/Code/scraper-autoentrada/docker-compose.yml | ❌ not running |
| reporteminoritario | — | ~/Code/reporteminoritario-transcript-fetcher/docker-compose.yml | ❌ not running |

## 4K Collection Tracker — self-hosted (2026-08-15)
`coleccion.matiasmassetti.com` — tracks Matias's physical 4K/Blu-ray/DVD collection
(`media_tracker` DB, table `media_items`; box sets go in `collections`/`collection_movies`).
Previously deployed frontend-only to Vercel (`4k-tracking.vercel.app`, repo
`github.com/mmassetti/4k-tracking` = `~/Code/media-tracker-api`), broken ("Failed to fetch
collections") — turned out to have **no Supabase dependency at all** (a red herring guess);
the real cause was a `media-tracker-api.service` systemd unit installed with the wrong path
(`/home/matias/media-tracker-api` instead of the actual `~/Code/media-tracker-api/backend`),
crash-looping (`226/NAMESPACE`) since whenever it was set up, plus the backend port was never
added to the Cloudflare Tunnel anyway.
**Rebuilt self-hosted**: `express.static` + SPA fallback added to `backend/src/server.ts` so
one container serves both the built frontend and the `/api/*` routes (same-origin, no CORS
needed). Multi-stage `Dockerfile` at repo root. `docker-compose.yml` joins the *existing*
`media-tracker-db_media_tracker_network` (external) so it reaches Postgres by container name
(`DB_HOST=media_tracker_db`) instead of the host LAN IP. Host port **3004** (3002 was already
Jellystat's). `VITE_TMDB_API_KEY` build arg reuses the same key as `cinemateca`. Tunnel
ingress + Access app ("Coleccion 4K", same email-OTP policy as the rest) added via API; the
DNS CNAME had to be added manually in the dashboard (this token still can't touch DNS — see
Cloudflare Tunnel URLs section). Old systemd unit needs manual removal (needs an interactive
sudo password, couldn't be done non-interactively) — see `TODO.md`.
**Data quality — fixed same day**: compared the DB (82 `media_items`) against a just-updated
Google Sheet inventory (85 rows) and resolved everything found: 12 duplicated titles removed
(kept the more complete/watched copy where the pair actually differed — Akira's purchase
price, The Exorcist's watched flag), John Wick: Chapter 4 corrected to Blu-ray, 16 owned titles
backfilled with full TMDB enrichment. Godzilla Minus One confirmed correctly owned (the Sheet,
not the DB, was wrong). DB now at 86 items. Full detail in `decisions/log.md`.
**"Add a movie" workflow — resolved, no Sheets sync needed**: dropped the two-way Sheet↔DB
sync idea. The app already had a working `/add` page (verified via a live API smoke test);
added `GET /api/media/export.csv` (button in Settings) so the Sheet is now a disposable,
always-current export instead of something to keep manually in sync. Three ways to add a
movie: the web form, telling Claude here, or bulk JSON import.
**Post-launch fixes/features (2026-08-15, same day)**: CSP from `helmet()` was blocking
`image.tmdb.org` posters and the frontend's direct `api.themoviedb.org` calls — allowlisted
both. `pg` was returning NUMERIC columns (`voteAverage`, `purchasePrice`) as strings, crashing
`ItemDetail` on `.toFixed()` — fixed globally via a `pg` type parser instead of patching each
call site. Added a `seenBefore` column/feature distinguishing "watched this physical copy"
from "had seen the movie before, in general" (independent booleans, both toggleable from the
Add/Edit form and the item detail page) — scoped to standalone items, not box sets/collections.
Full history in the repo's own commits (`~/Code/media-tracker-api`, pushed via SSH — the HTTPS
remote has no stored credential from this session).
**2026-12-12**: "Failed to fetch" after the 7-day Access session = the PWA service worker serving `index.html`
from cache; fixed (no navigation fallback). Rule: PWAs behind Access must never answer navigations from the SW.

## Documentation — LeafWiki tried and dropped (2026-08-15, same day)
Trialed as a wiki layer over `~/homelab`'s docs; dropped because its Markdown import is
web-UI-only (no API) and its API keys are read-only — no programmatic way to keep it in sync,
so every doc change would need a manual ZIP re-upload. `docker compose down` already run;
`/opt/docker/configs/leafwiki/` still has the compose file + a small leftover `data/` dir if
ever revisited (a future version with a real write API would change the calculus). Full story
in `services/services.md` § Documentation and `decisions/log.md`.

## System Services (non-Docker)
- CasaOS: **disabled 2026-12-12** (`systemctl disable --now`, not uninstalled — don't run `casaos-uninstall`, it offers to delete Docker containers). Replaced by File Browser (`archivos.`) + Finder over Samba
- Samba (`smbd`): shares `DATA` (`/DATA`) and `Media` (`/DATA/Media`, Seagate), `valid users = matias`, no guest (`map to guest = never`), config in `/etc/samba/smb.homelab.conf` (2026-12-12; before that CasaOS shared them guest + read-write as root). Mac: Finder → `smb://192.168.1.239/Media`, "Usuario registrado"
- Tailscale (tailscaled)
- SSH, cron, Docker

## Key Paths
| Path | Contents |
|------|----------|
| `/opt/docker/docker-compose.yml` | Main homelab compose |
| `/opt/docker/configs/<svc>/` | Per-service Docker configs |
| `/mnt/nas/` | NAS SMB mount (Peliculas, Series, Music, downloads, Libros, Backups) |
| `/mnt/nas-nfs/` | NAS NFS mount (OpenCloud ext4 image file) |
| `/mnt/opencloud/` | Loop mount of OpenCloud ext4 image (container volume) |
| `/DATA/Media/` | Seagate 4TB USB (legacy, 99% full) |
| `/opt/images/` | Shared images dir (Nextcloud + image-server) |
| `~/Code/` | All development projects (7 repos) |
| `~/homelab/file-structure.md` | Full file tree documentation |

## Conventions
- Compose files: main stack in `/opt/docker/`, projects in their own dirs
- Config: `/opt/docker/configs/<service>/`
- Decisions: `~/homelab/decisions/log.md`

## IMPORTANT: Keep Docs in Sync
Whenever you make infrastructure changes (add/remove containers, change ports, modify
network config, update mounts, add services, change compose files, etc.), you MUST also:
1. Update the relevant file(s) in this repo (services.md, network.md, hardware/, etc.)
2. Update THIS file (CLAUDE.md) if the change affects the high-level summary
3. Add a decision record to `decisions/log.md` for significant architectural choices
4. Commit the doc changes alongside or immediately after the infrastructure change

## Tailscale Devices
_(verified 2026-08-09 via `tailscale status`)_
- homelab (100.112.136.118) — always on, tags `SSH`+`Subnets`, advertises approved subnet route 192.168.1.0/24. Not currently an exit node.
- MacBook Pro (100.102.177.38)
- Samsung S23 Ultra (100.111.162.37) — intermittent
- MagicDNS domain: `tail076e1b.ts.net` — use `ssh matias@homelab` for remote access, falls back to the IP above. Tailscale SSH requires periodic browser re-auth ("check mode"); see `network/network.md` for details.

## Other Devices (not on this server)
- **Gaming PC**: AMD Ryzen 5 2600, RX 570 8GB, 16GB DDR4, Win 10, DHCP
- **MacBook M4 Pro**: Primary dev machine, SSH to homelab
- **NVIDIA Shield Pro TV**: Jellyfin client (video) + Symfonium (music, added 2026-08-20, points at Navidrome via LAN IP), living room → HDMI to Samsung HW-Q605C soundbar (Atmos) → HDMI to projector. Full chain: `hardware/living-room.md`
- **BenQ X3000i**: 4K projector (XPR, no Dolby Vision), living room, fed by the soundbar's HDMI out
- **Samsung S23 Ultra**: Mobile access to services
