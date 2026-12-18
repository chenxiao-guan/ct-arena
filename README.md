# ct-arena

Product layer for [`ct-engine`](https://github.com/chenxiao-guan/ct-engine): an HTTP +
Socket.IO match server, an agent plug-in surface, and a slim [Twinleaf](https://twinleaf.gg) (`ptcg-play-react`)
web UI fork.

`ct-engine` stays a pure deterministic rules engine (Rust + PyO3); `ct-arena` owns everything
around it: transport, rooms/sessions, agent hosting, the Twinleaf protocol adapter, and
deployment. The split is tracked in [ct-engine#6](https://github.com/chenxiao-guan/ct-engine/issues/6).

> **Status: local hotseat demo works with card art and a battle log.** `python -m ct_arena`
> serves a self-contained page at `/play`: paste/upload two PTCGL decklists (or pick built-in
> decks), start a match, and play both seats in one browser. It uses `ct-engine==0.3.0`
> (Standard 100% / GHIJ), semantic actions, card images from a public CDN, and an action log
> with inferred coin results. Twinleaf fork, persistence, replay/undo, auth, and the AI
> product flow are still pending — see
> [issue #1](https://github.com/chenxiao-guan/ct-arena/issues/1).

## Layers

```
┌─────────────────────────────────────────────────────────────┐
│ web/  Twinleaf slim fork (planned; placeholder today)       │
│   TablePage · TablePromptLayer · replay controls            │
└───────────────▲─────────────────────────────────────────────┘
                │ ptcg-server-compatible Socket.IO + REST
┌───────────────┴─────────────────────────────────────────────┐
│ server/ct_arena                                             │
│   FastAPI REST · python-socketio · rooms · matches          │
│   static/hotseat.html (built-in local play page at /play)   │
│   agents/ (random, first-legal, plug-in protocol)           │
│   twinleaf/ (state + prompt adapter)                        │
└───────────────▲─────────────────────────────────────────────┘
                │ ct-ui/1  (contracts/)
┌───────────────┴─────────────────────────────────────────────┐
│ ct-engine (PyO3): Game · ui_snapshot · action_descriptors    │
│   fallback: observe_view · legal_actions · event_log        │
│   omniscient_view · event_log · Replay · deterministic seed │
└─────────────────────────────────────────────────────────────┘
```

Fog-of-war is enforced at the server boundary: a snapshot is always rendered for exactly one
seat. The omniscient view is only reachable through an opt-in route that is disabled by default.

## Layout

| Path | Purpose |
| --- | --- |
| `server/ct_arena/` | FastAPI app, Socket.IO server, rooms/matches, agents, Twinleaf adapter |
| `server/ct_arena/static/hotseat.html` | Self-contained local hotseat UI served at `/play` |
| `server/ct_arena/static/fonts/` | Bundled Barlow Condensed display webfont (OFL 1.1) |
| `server/tests/` | Unit + contract tests (engine-free by default, real-engine smoke is opt-in) |
| `contracts/ct-ui/1/` | Draft JSON Schema for the UI protocol + golden fixtures |
| `web/` | Twinleaf fork placeholder (README + attribution; no `node_modules` vendored) |
| `deploy/` | Dockerfile, compose file, and run notes |
| `docs/ARCHITECTURE.md` | Layer boundaries, protocol flow, roadmap |
| `.github/workflows/` | Python lint/test and web build CI |

## Install the engine

`ct-engine==0.3.0` is declared in `pyproject.toml` and published on PyPI. If your pip is
configured with a mirror that lags behind, install from PyPI explicitly:

```bash
pip install --index-url https://pypi.org/simple "ct-engine==0.3.0"
pip install -e ".[dev]"
```

Local alternative (same idea, never copy engine sources into this repo):

```bash
pip install /path/to/ct-engine/dist/ct_engine-0.3.0-*.whl
# or, for engine development:
cd /path/to/ct-engine/py && maturin develop --release
```

**Semantic action labels** (e.g. “Attach Basic Fire Energy to Charizard ex”) require the
engine-side `ct-ui/1` API (`Game.ui_snapshot`, `Game.action_descriptors`), which 0.2.x/0.3.x has.
Very old 0.1.0 wheels still run, but buttons fall back to `Action <index>`.

## Run the server

```bash
python -m ct_arena --host 127.0.0.1 --port 8000
# or: uvicorn ct_arena.main:app --reload
```

Open **http://127.0.0.1:8000/play**.

### Play locally (hotseat, no AI)

1. Pick a built-in deck for each side, or paste / upload a PTCGL decklist (exactly 60 cards).
   “载入示例卡组” fills both sides with a valid example.
2. Set a seed and click “开始对局”.
3. The page follows the acting seat. Click any action button to submit it; the next seat's
   view loads automatically. Use the `P0` / `P1` tabs to inspect either side.
4. Hand cards double as filters: click one to show only its actions, click again (or the
   “取消筛选” chip) to clear. Double-click a hand card for its full art and metadata;
   board cards open on a single click.
5. Evolution actions have their own green “进化” section at the top of the rail, the target
   Pokémon is outlined in green, and its card sheet offers an evolve button. A Pokémon
   played this turn cannot evolve yet; its sheet says so.
6. Deck and discard searches (Nest Ball, Ultra Ball, Buddy-Buddy Poffin, Night Stretcher, …)
   open a carousel. It starts on the legal cards only (`基础宝可梦` for Nest Ball, for
   example), with an **全部** toggle to browse the whole deck; illegal cards stay visible but
   locked. Click cards to multi-select and confirm, or use **完成选择** to finish early.
   **收起** hides the dialog without cancelling the search — a `检索中` pill reopens it.
   The same carousel is the viewer for the discard pile, lost zone and face-up prizes.
7. “新对局” returns to deck setup. The battle log on the right keeps the turn history and
   has its own “回到最新” jump when you scroll back.

The page is a single static HTML file with no build step; the only other asset is the
bundled display webfont (Barlow Condensed, SIL OFL 1.1 — see
`server/ct_arena/static/fonts/OFL.txt`), served from `/static/fonts/`. Card art is **proxied
by the arena** (`/api/v1/card-images/<card_id>`): the server fetches it from the public TCGdex CDN
once, caches it under `~/.cache/ct-arena/card-images` (override with
`CT_ARENA_IMAGE_CACHE`), and serves it same-origin. Browsers therefore never need direct
access to `assets.tcgdex.net`, which matters on networks that block or throttle it. 13
custom/fictional cards have no public art and fall back to a text tile. All match state is
in-process and disappears on restart.

### Card art and battle log

- `GET /api/v1/cards` includes `image` (what the UI loads) and `image_source` (the public CDN
  base URL, kept for attribution/debugging) when TCGdex knows the card name. With the proxy
  on, `image` is `/api/v1/card-images/<id>`; append `?size=low` (tiles) or `?size=high`
  (preview). `CT_ARENA_IMAGE_PROXY=0` restores direct CDN URLs for clients that can reach it.
- The cache is lazy and disposable: nothing is committed to the repo and nothing ships in
  the wheel. Delete the directory (or call `ct_arena.images.clear_cache()`) to force a
  refetch. Regenerate the card-name → URL mapping with `python scripts/gen_card_images.py`
  (needs network + `ct_engine`).
- `GET /api/v1/matches/{id}/log?seat=` returns the arena battle log: submitted actions,
  engine turn/KO/prize/shuffle events, damage/energy notes, and coin results.
- **Coin results are inferred** from public before/after state changes for Crushing Hammer,
  Pokémon Catcher, Energy Sticker, and coin-flip attack extras. They are marked `inferred:
  true` in the log and “推断” in the UI. `ct-engine` 0.2.x/0.3.x does not emit a coin-flip event
  yet, so ambiguous cases say `unknown` rather than guessing.

```bash
curl -s localhost:8000/healthz
# {"status":"ok","engine":"ct_engine 0.3.0",...}

curl -s -X POST localhost:8000/api/v1/matches \
  -H 'content-type: application/json' \
  -d '{"p0_deck":"fire","p1_deck":"water_grass","seed":42}'

curl -s "localhost:8000/api/v1/matches/<id>/view?seat=0"
curl -s "localhost:8000/api/v1/matches/<id>/legal?seat=0"
# action is an index from snapshot.actions / legal_actions
curl -s -X POST "localhost:8000/api/v1/matches/<id>/actions" \
  -H 'content-type: application/json' -d '{"seat":0,"action":64}'
```

Deck values are either a `builtin_decks()` key (`fire`, `water_grass`, `Charizard/Pidgeot`,
`Dragapult`, …) or an explicit list of 60 card IDs. For pasted PTCGL text, call
`POST /api/v1/decks/parse` first and pass its `card_ids`. OpenAPI docs are at `/docs`.

### REST surface

| Method | Path | Notes |
| --- | --- | --- |
| `GET` | `/play` | Self-contained local hotseat page (`/` redirects here) |
| `GET` | `/healthz` | Liveness + whether `ct_engine` imported |
| `GET` | `/readyz` | Readiness (engine importable) |
| `GET` | `/api/v1/version` | `ct-arena` / `ct-engine` / protocol versions |
| `GET` | `/api/v1/decks` | Built-in deck names and sizes |
| `GET` | `/api/v1/agents` | Registered agent ids |
| `GET` | `/api/v1/cards` | Card metadata + `image` / `image_source` for the UI |
| `GET` | `/api/v1/card-images/{card_id}?size=low\|high` | Proxied, disk-cached card art (404 when unavailable) |
| `GET` | `/api/v1/decks/example` | Valid 60-card PTCGL example text |
| `POST` | `/api/v1/decks/parse` | Parse PTCGL text → 60 engine card ids |
| `POST` | `/api/v1/matches` | Create a match (`p0_deck`, `p1_deck`, `seed`, `p0_agent`, `p1_agent`); mode is derived |
| `GET` | `/api/v1/matches` | List match summaries |
| `GET` | `/api/v1/matches/{id}` | Match metadata |
| `GET` | `/api/v1/matches/{id}/view?seat=` | Fog-isolated `ct-ui/1` snapshot |
| `GET` | `/api/v1/matches/{id}/legal?seat=` | Legal actions for that seat |
| `GET` | `/api/v1/matches/{id}/events?seat=` | Visibility-filtered engine event log |
| `GET` | `/api/v1/matches/{id}/log?seat=` | Arena battle log (actions, inferred coins, notes, events) |
| `POST` | `/api/v1/matches/{id}/actions` | Submit one action |
| `POST` | `/api/v1/matches/{id}/ai-step` | Let the seat's agent play one action |
| `GET` | `/api/v1/matches/{id}/oracle?seat=` | Ground truth; **403 unless `CT_ARENA_ALLOW_OMNISCIENT=1`** |
| `DELETE` | `/api/v1/matches/{id}` | Drop a match |

### Socket.IO events

Namespace `/`:

| Direction | Event | Payload |
| --- | --- | --- |
| server → client | `arena:hello` | `{protocol, server_version}` |
| client → server | `match:join` | `{match_id, seat}` |
| client → server | `match:view` | `{match_id, seat}` |
| client → server | `match:action` | `{match_id, seat, action}` |
| client → server | `match:leave` | `{match_id, seat}` |
| server → seat room | `match:state` | `ct-ui/1` snapshot (private to that seat) |
| server → other seats | `match:update` | `{match_id, seq}` — re-fetch your own view |
| server → client | `arena:error` | `{code, message}` |

`match:state` is only emitted into `match:<id>:seat:<seat>`, never into the shared match
room, so one seat's hidden zones are not broadcast to the opponent.

## Security boundary (skeleton)

Fog isolation is enforced when **building** payloads, but there is no authentication yet:
the `seat` parameter is self-asserted, so anyone who knows a match id can request either
seat's view. Run this only on a trusted network. Seat tokens / signed session cookies and
per-seat authorization are required before public exposure and are tracked in the
implementation issue.

## Contracts

`contracts/ct-ui/1/` holds the draft JSON Schema for the engine ↔ server ↔ UI protocol:
`ui-snapshot`, `ui-action`, `event-log`, plus a `prompt-kinds.json` mapping that mirrors the
engine's `pending_kind` codes. Golden fixtures are regenerated from deterministic engine runs
and validated in CI; they include semantic `actions` when the wheel exposes the engine UI API.

The engine side is authoritative for the snapshot body; the arena adds `match_id`, `seq`,
`mode`, `seats`, and `result`. This is still a draft and will be reconciled with the final
engine-side `ct-ui/1` in ct-engine#6.

## Twinleaf attribution

`web/` is a planned local, slim fork of Twinleaf / `ptcg-play-react` (MIT). We do not
upstream changes to it. Its license and attribution are preserved in
[`web/ATTRIBUTION.md`](web/ATTRIBUTION.md). No official Pokémon card images are bundled or
mirrored by this repository.

## License

[MIT](LICENSE).
