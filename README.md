# ct-arena

Product layer for [`ct-engine`](https://github.com/chenxiao-guan/ct-engine): an HTTP +
Socket.IO match server, an agent plug-in surface, and a slim [Twinleaf](https://twinleaf.gg) (`ptcg-play-react`)
web UI fork.

`ct-engine` stays a pure deterministic rules engine (Rust + PyO3); `ct-arena` owns everything
around it: transport, rooms/sessions, agent hosting, the Twinleaf protocol adapter, and
deployment. The split is tracked in [ct-engine#6](https://github.com/chenxiao-guan/ct-engine/issues/6).

> **Status: runnable skeleton.** The server boots, rooms/matches and the REST + Socket.IO
> surfaces work against the real `ct_engine`, and the `ct-ui/1` contract has draft schemas and
> golden fixtures. The full Twinleaf UI fork, semantic `UiAction` labels, and the complete
> match loop are not implemented yet — see the tracking issue.

## Layers

```
┌─────────────────────────────────────────────────────────────┐
│ web/  Twinleaf (ptcg-play-react) slim fork                  │
│   TablePage · TablePromptLayer · replay controls            │
└───────────────▲─────────────────────────────────────────────┘
                │ ptcg-server-compatible Socket.IO + REST
┌───────────────┴─────────────────────────────────────────────┐
│ server/ct_arena                                             │
│   FastAPI REST · python-socketio · rooms · matches          │
│   agents/ (random, first-legal, plug-in protocol)           │
│   twinleaf/ (state + prompt adapter)                        │
└───────────────▲─────────────────────────────────────────────┘
                │ ct-ui/1  (contracts/)
┌───────────────┴─────────────────────────────────────────────┐
│ ct-engine (PyO3): Game · observe_view · legal_actions       │
│   omniscient_view · event_log · Replay · deterministic seed │
└─────────────────────────────────────────────────────────────┘
```

Fog-of-war is enforced at the server boundary: a snapshot is always rendered for exactly one
seat. The omniscient view is only reachable through an opt-in route that is disabled by default.

## Layout

| Path | Purpose |
| --- | --- |
| `server/ct_arena/` | FastAPI app, Socket.IO server, rooms/matches, agents, Twinleaf adapter |
| `server/tests/` | Unit + contract tests (engine-free by default, real-engine smoke is opt-in) |
| `contracts/ct-ui/1/` | Draft JSON Schema for the UI protocol + golden fixtures |
| `web/` | Twinleaf fork placeholder (README + attribution; no `node_modules` vendored) |
| `deploy/` | Dockerfile, compose file, and run notes |
| `docs/ARCHITECTURE.md` | Layer boundaries, protocol flow, roadmap |
| `.github/workflows/` | Python lint/test and web build CI |

## Install the engine (not on PyPI yet)

`ct-engine==0.1.0` is declared in `pyproject.toml`, but its wheel is not published to PyPI.
Until it is, install it locally first — **never copy engine sources into this repo**.

```bash
# Option A: install a locally built wheel (fast, no Rust toolchain needed)
pip install /path/to/ct-engine/dist/ct_engine-0.1.0-*.whl

# Option B: develop the engine from source (rebuilds the PyO3 module)
cd /path/to/ct-engine/py && maturin develop --release

# Then install ct-arena; pip sees ct-engine as already satisfied
pip install -e ".[dev]"
```

If `ct-engine` is already installed, plain `pip install -e ".[dev]"` succeeds offline-style.
The exact pin is deliberate: the `ct-ui/1` shapes and adapter mirror `observe_view` /
`event_log` serialization.

## Run the server

```bash
python -m ct_arena --host 127.0.0.1 --port 8000
# or: uvicorn ct_arena.main:app --reload
```

```bash
curl -s localhost:8000/healthz
# {"status":"ok","engine":"ct_engine 0.1.0",...}

curl -s -X POST localhost:8000/api/v1/matches \
  -H 'content-type: application/json' \
  -d '{"p0_deck":["fire"],"p1_deck":["water_grass"],"seed":42}'

curl -s "localhost:8000/api/v1/matches/<id>/view?seat=0"
curl -s "localhost:8000/api/v1/matches/<id>/legal?seat=0"
curl -s -X POST "localhost:8000/api/v1/matches/<id>/actions" \
  -H 'content-type: application/json' -d '{"seat":0,"action":0}'
```

Deck values are either a `builtin_decks()` key (`fire`, `water_grass`, `Charizard/Pidgeot`,
`Dragapult`, …) or an explicit list of 60 card IDs. OpenAPI docs are at `/docs`.

### REST surface

| Method | Path | Notes |
| --- | --- | --- |
| `GET` | `/healthz` | Liveness + whether `ct_engine` imported |
| `GET` | `/readyz` | Readiness (engine importable) |
| `GET` | `/api/v1/version` | `ct-arena` / `ct-engine` / protocol versions |
| `GET` | `/api/v1/decks` | Built-in deck names and sizes |
| `GET` | `/api/v1/agents` | Registered agent ids |
| `POST` | `/api/v1/matches` | Create a match (`p0_deck`, `p1_deck`, `seed`, `p0_agent`, `p1_agent`); mode is derived |
| `GET` | `/api/v1/matches` | List match summaries |
| `GET` | `/api/v1/matches/{id}` | Match metadata |
| `GET` | `/api/v1/matches/{id}/view?seat=` | Fog-isolated `ct-ui/1` snapshot |
| `GET` | `/api/v1/matches/{id}/legal?seat=` | Legal actions for that seat |
| `GET` | `/api/v1/matches/{id}/events?seat=` | Visibility-filtered event log |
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

`contracts/ct-ui/1/` is the draft JSON Schema for the engine ↔ server ↔ UI protocol:
`ui-snapshot`, `ui-action`, `event-log`, plus a `prompt-kinds.json` mapping that mirrors the
engine's `pending_kind` codes. Golden fixtures are validated in CI. This contract is proposed
by ct-arena and will be finalized together with the engine-side types in ct-engine#6.

## Twinleaf attribution

`web/` is a local, slim fork of Twinleaf / `ptcg-play-react` (MIT). We do not upstream changes to it. Its license and attribution are preserved in
[`web/ATTRIBUTION.md`](web/ATTRIBUTION.md). No official Pokémon card images are bundled or
mirrored by this repository.

## License

[MIT](LICENSE).
