# Architecture

## Goal

`ct-arena` is the **product layer** for [`ct-engine`](https://github.com/chenxiao-guan/ct-engine).
It owns everything that is not card-game rules: HTTP/Socket.IO transport, rooms and
matches, agent hosting, the Twinleaf protocol adapter, and deployment.

```
┌───────────────────────────────────────────────────────────────┐
│ web/ — Twinleaf (ptcg-play-react) slim fork                   │
│   TablePage · TablePromptLayer · replay controls              │
└──────────────▲────────────────────────────────────────────────┘
               │ Socket.IO (ct-ui/1) + small REST surface
┌──────────────┴────────────────────────────────────────────────┐
│ server/ct_arena                                               │
│   api.py            FastAPI app factory, REST, error mapping  │
│   socketio_server.py python-socketio events, match rooms      │
│   match.py          Match / MatchRegistry, seat ownership     │
│   protocol.py       ct-ui/1 envelope + UiAction descriptors   │
│   engine.py         GameHandle port + lazy ct_engine loader   │
│   agents/           Agent protocol, random/heuristic, registry │
│   twinleaf/         public-state + prompt adapter             │
└──────────────▲────────────────────────────────────────────────┘
               │ ui_snapshot / action_descriptors (falls back to observe_view)
               │ event_log / step / deterministic seed
┌──────────────┴────────────────────────────────────────────────┐
│ ct-engine (Rust + PyO3, package `ct_engine`)                  │
│   Game · Replay · builtin_decks · rule_hash                   │
└───────────────────────────────────────────────────────────────┘
```

Dependency direction is strictly downward. The engine never imports the arena; the arena
talks to the engine through the narrow `GameHandle` port and never re-implements rules.

## Why a separate repository

- `ct-engine` stays a pure, deterministic engine (rules, replay, PyO3 API) that is usable
  headless for research (`BatchEnv`, `CT-Bench`) without FastAPI/Socket.IO baggage.
- `ct-arena` can iterate on product/UI concerns and deploy independently.
- The contract between them is versioned JSON (`contracts/ct-ui/1`), so either side can be
  replaced or faked in tests.
- The Twinleaf fork is display-layer code under MIT; keeping it here makes attribution and
  the "no upstream submissions" rule explicit.

## Match lifecycle

1. `POST /api/v1/matches` resolves both decks (`builtin_decks()` name or 60 card IDs),
   validates agent ids, then instantiates `ct_engine.Game(deck0, deck1, seed)`.
2. A `Match` stores the game handle, seat descriptors (`human`/`agent`), agents, the seed,
   the action history, and a monotonically increasing `seq`.
3. Every read calls `Game.ui_snapshot(seat)` when the wheel exposes the engine-side
   `ct-ui/1` API (semantic actions, `pending`, `action_space`) and wraps it with arena
   metadata. Older wheels fall back to `Game.observe_view(seat)` plus raw
   `engine_index` descriptors.
4. `POST /actions` checks the seat owns the turn, checks the index is in
   `Game.legal_actions()`, calls `Game.step()`, appends history, bumps `seq`, and returns the
   new snapshot. Socket.IO broadcasts the same snapshot to the match room.
5. AI seats are advanced explicitly with `POST /ai-step` (skeleton) or by a client loop.
   The agent receives the same fog-isolated view a human would and one of the legal indices.
6. Each submitted action is recorded in the arena battle log together with its semantic
   descriptor. Public engine events (turn, KO, prize, shuffle, finish) are appended; private
   hand selections are redacted for the other seat. ``GET /matches/{id}/log?seat=`` and the
   snapshot's ``log`` field expose the filtered entries.
6. Match state is in-memory and single-process. Deletion drops it; replay persistence is
   future work built on the deterministic `(seed, decks, actions[])` tuple.

## Fog-of-war invariants

These are enforced at the server boundary, not trusted to the UI:

1. A snapshot is always rendered for exactly one `seat`; `view.viewer == seat`.
2. The opponent's hand never appears — only `opp_hand_count`.
3. `legal_actions` is empty unless that seat is the acting player.
4. `Match.submit` rejects a seat that is not acting (`not_your_turn`) and a seat controlled
   by an agent (`seat_not_human`).
5. The oracle (`omniscient_view`) is a separate route that returns **403** unless
   `CT_ARENA_ALLOW_OMNISCIENT=1`; it is never part of a normal snapshot or broadcast.
6. The Twinleaf adapter maps only public zones plus the viewer's own hand; tests assert the
   opponent's `hand` is `null`.
7. Socket.IO emits `match:state` only to the private `match:<id>:seat:<seat>` room and sends
   `match:update` (no hidden data) to the other seats.

**Authentication is out of scope for the skeleton.** The `seat` parameter is self-asserted,
so isolation is about payload construction, not access control. Seat tokens or signed
session cookies are required before exposing the server publicly.

## ct-ui/1 contract

`contracts/ct-ui/1/` holds the draft schemas. The envelope adds match identity, sequencing,
seat descriptors, prompt metadata, and legal actions to the engine view. `view` is a
documented core with `additionalProperties: true` because ct-engine#6 has not frozen a
dedicated UI struct yet; everything outside `view` is closed.

The engine-side protocol is defined in ct-engine#6 as `Game.ui_snapshot`,
`action_descriptors`, `describe_action`, and `event_log_from`, with its own
`contracts/ct-ui/1/` golden fixtures. `Match` now consumes `ui_snapshot` when available and
wraps it with arena metadata; the fallback path synthesizes `engine_index` actions so older
wheels still work.

Still pending on the engine side:

- `EventLog` incremental delivery is available as `event_log_from`, but the arena only
  exposes `event_log` today;
- `HistoryTree` / snapshot stack for undo and replay branching.

`ct-arena` builds against the current engine and upgrades when those land.

## Agents

`Agent` is a two-method protocol: an id and `choose(view, legal) -> int`. The registry maps
an id to a factory; one instance is created per match, so stateful policies (PyTorch/ONNX)
can keep caches. Built-ins are `random` and `heuristic` (first legal action). Agent errors
surface as `illegal_action`; the server never lets an agent submit outside the legal set.

## Card art and battle log

Card metadata comes from the engine (`all_card_data()`); image URLs come from a generated
JSON map (`scripts/gen_card_images.py`, TCGdex public assets) keyed by card name. The arena
stores only URLs, never images. Custom/fictional cards absent from TCGdex fall back to a text
tile.

Browsers do not load the CDN directly. `GET /api/v1/card-images/{card_id}?size=low|high`
fetches the public image on first use, validates it, writes it atomically to a disposable
cache (`CT_ARENA_IMAGE_CACHE`, default `~/.cache/ct-arena/card-images`), and serves it
same-origin with an immutable cache header. This keeps art working for clients whose network
blocks or throttles `assets.tcgdex.net`, and gives repeat loads ~1 ms latency. Concurrent
requests for the same file are serialized by a per-file lock; an upstream failure returns
404 so the UI degrades to a text tile instead of a broken image. Nothing is bundled in the
repository or the wheel, so the license/attribution story is unchanged.

The engine's `EventLog` has no coin-flip event, so the arena infers coin results from public
before/after state changes for Crushing Hammer, Pokémon Catcher, Energy Sticker and coin-flip
attack extras (`CoinFlipCondition`, `CoinFlipBonusDamage`, `CoinFlipOrNothing`,
`MultiCoinDamage`, `FlipUntilTailsDamage`). Inferred entries are explicitly marked; unknown
cases stay unknown rather than guessing. A future engine-side `CoinFlip` event can replace
the inference without changing the UI envelope.

## Twinleaf adapter

`ct_arena.twinleaf.adapter` converts a snapshot to public `State`-like JSON for the fork:
both players' public zones, own hand, prize counts, stadium, prompt, and logs.
`ct_arena.twinleaf.prompts` maps the engine's 29 `pending_kind` codes (0–28) to Twinleaf
prompt types; the canonical table lives in `contracts/ct-ui/1/prompt-kinds.json` and a test
keeps both in sync.

## Testing strategy

- **Engine-free**: `FakeGame` implements `GameHandle`; API, match, agent, protocol and
  adapter tests run without the native wheel. API output is validated against the JSON
  schemas on every create/submit.
- **Real engine**: `server/tests/test_engine_smoke.py` uses the local wheel when importable
  and is skipped otherwise. It validates a real snapshot, action, event log, and oracle.
- **Fixtures**: golden payloads are generated deterministically from seed 42 plus a fixed
  action sequence via `scripts/gen_contract_fixtures.py`; with a UI-capable wheel they
  include semantic `actions` and `pending`.
- **Web**: `/play` is a single static HTML file served by FastAPI; pytest asserts the route
  returns the page. No Node build is required for the local hotseat demo. jsdom is used
  manually against a live server to exercise deck setup, card preview, actions and log.
- **Battle log**: unit tests cover coin inference (Crushing Hammer energy delta, condition,
  bonus-damage, multi-coin) and private-action redaction; the API test asserts the `/log`
  endpoint and snapshot `log` field.

## Deployment

One process runs FastAPI + Socket.IO (`uvicorn ct_arena.main:app`). Matches are in memory,
so horizontal scaling requires a shared match store and a Socket.IO message queue. See
`deploy/README.md`. The Docker image installs a `ct-engine` wheel; it never vendors engine
sources.

## Non-goals for the skeleton

- AI product flow, matchmaking, persistence.
- Login, lobby, chat, or marketplace.
- Twinleaf fork vendoring (planned; the built-in `/play` page covers local hotseat first).
- Bundling official card art.
- Re-implementing rules outside `ct-engine`.

## Roadmap

1. Add an engine-side `CoinFlip` event so the log no longer needs inference.
2. Reconcile the arena envelope with the final engine-side `ct-ui/1` schema.
3. Persist matches + action history; replay/undo via deterministic re-simulation.
4. Vendor the Twinleaf fork and wire `TablePage` to `ct-ui/1` (replace `/play`).
4. Agent plug-ins for ONNX/PyTorch with a model-loading endpoint.
5. Multi-worker session store and deployment hardening.
