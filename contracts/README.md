# ct-ui/1 contracts

Draft wire contract between `ct-engine` (optionally), `ct-arena`, and the Twinleaf fork.

| File | Meaning |
| --- | --- |
| `schema/ui-snapshot.schema.json` | One-seat fog-isolated snapshot envelope |
| `schema/ui-action.schema.json` | Legal action descriptor |
| `schema/event-log.schema.json` | Visibility-filtered event stream |
| `prompt-kinds.json` | `pending_kind` code → Twinleaf prompt type |
| `fixtures/*.json` | Golden payloads validated in CI |

## Draft status and engine-side convergence

These schemas are proposed by ct-arena and are **not yet frozen**. `ct-engine#6` is
concurrently landing the engine-side `ct-ui/1` (`Game.ui_snapshot`, `action_descriptors`,
`describe_action`, `event_log_from`) together with its own golden fixtures. When a wheel
containing those APIs is published, the arena envelope below will be collapsed onto the
engine snapshot plus a small set of arena fields (`match_id`, `seq`, `mode`, `seats`),
and this directory will mirror the engine schema instead of wrapping `observe_view`.

Until then, treat the engine repository's `contracts/ct-ui/1/` as authoritative for the
**snapshot body**, and this directory as the **server envelope proposal**. Two things are
still owned by ct-engine#6 and will change the contract:

1. **Semantic `UiAction`** — today the arena emits `kind: "engine_index"` with a raw
   discrete action id. The engine will emit typed actions (`play_card`, `attach_energy`,
   `choose_pokemon`, …) with source/target slots and display labels.
2. **Engine-side `UiSnapshot` / `EventLog` types** — `view` currently mirrors
   `Game.observe_view(seat)` directly. Once the engine stabilizes a dedicated UI struct,
   this envelope can narrow its `view` definition.

Snapshots also carry an arena-owned `log` array (actions, engine events, state notes and
inferred coin results); it is not part of the engine snapshot body.

`view.additionalProperties` is therefore `true`: core fields are required and validated,
unknown engine fields pass through. Everything outside `view` is closed
(`additionalProperties: false`) so the arena cannot silently leak a new top-level field.

## Fog-of-war rules

- A snapshot is always built for exactly one `seat`; `view.viewer` must equal `seat`.
- The opponent's hand is never present: only `opp_hand_count`.
- `legal_actions` is non-empty only for the seat that must act.
- The omniscient/oracle payload is a separate endpoint, disabled by default.

## Fixtures

`fixtures/` is generated from deterministic engine runs (seed + fixed action sequence)
and checked into git so schema drift is visible in review. Regenerate with:

```bash
python scripts/gen_contract_fixtures.py
```

Fixtures are validated by `server/tests/test_contracts.py`, which also asserts that
`prompt-kinds.json` and `ct_arena.twinleaf.prompts.PENDING_KIND_TO_PROMPT` agree.

## Versioning

Breaking changes require a new directory (`ct-ui/2`), not an edit to `ct-ui/1`. Additive,
optional fields are allowed within `ct-ui/1`; required fields are not.
