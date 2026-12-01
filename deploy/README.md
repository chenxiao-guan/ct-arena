# Deploy

Two supported paths today; Docker is gated on a reachable `ct-engine` wheel.

## 1. Local process (verified)

```bash
# from the repo root; engine already installed from a local wheel
python -m ct_arena --host 0.0.0.0 --port 8000
# open http://127.0.0.1:8000/play for the local hotseat page
```

Put a reverse proxy (Caddy/nginx) in front for TLS. Socket.IO needs WebSocket upgrade
headers and, if you scale past one worker, sticky sessions.

## 2. Docker / Compose (blocked until the wheel is published or hosted)

`ct-engine==0.2.0` is on PyPI, so the default spec resolves. If the build host uses a
lagging mirror, pass a PyPI index or a wheel URL the build container can fetch:

```bash
# build from the repository root
docker build -f deploy/Dockerfile \
  --build-arg CT_ENGINE_SPEC='ct-engine==0.2.0' \
  -t ct-arena:dev .

docker run --rm -p 8000:8000 ct-arena:dev

# or:
CT_ENGINE_SPEC='ct-engine==0.2.0' docker compose -f deploy/compose.yaml up --build
```

Do not copy `ct-engine` sources into the image; install the wheel.

## Environment

| Variable | Default | Meaning |
| --- | --- | --- |
| `CT_ARENA_HOST` | `127.0.0.1` | Bind address |
| `CT_ARENA_PORT` | `8000` | Bind port |
| `CT_ARENA_CORS_ORIGINS` | `*` | Comma-separated allowed origins |
| `CT_ARENA_ALLOW_OMNISCIENT` | `0` | **Leaks hidden information.** Local analysis only |
| `CT_ARENA_MAX_MATCHES` | `64` | In-memory match cap |
| `CT_ARENA_LOG_LEVEL` | `info` | uvicorn log level |
| `CT_ARENA_IMAGE_PROXY` | `1` | Proxy card art through the server (disk-cached) |
| `CT_ARENA_IMAGE_CACHE` | `~/.cache/ct-arena/card-images` | Card art cache directory (disposable) |

## Card art cache

Card art is proxied by the arena and cached on disk, so clients (and their networks) never
talk to `assets.tcgdex.net`. The cache directory is configurable and disposable: delete it
to reclaim space, and the next page view refetches what it needs (~12 KB per tile, ~60 KB
per preview; a fully explored catalog is roughly 150 MB). The container still needs outbound
HTTPS to the CDN the first time a card is shown; if the host is offline, tiles fall back to
text rather than breaking the board. `CT_ARENA_IMAGE_PROXY=0` switches back to direct CDN
URLs in `/api/v1/cards`.

## Security caveat

No authentication yet: callers self-assert `seat`, and `CT_ARENA_ALLOW_OMNISCIENT=1` exposes
both hands. Keep it on localhost/a trusted network; add seat tokens before public exposure.

## State model caveat

Matches live in process memory and Socket.IO rooms are per-worker. Run **one** worker
today. Multi-worker/HA needs a shared match store and a Socket.IO message queue adapter;
tracked in the implementation issue.
