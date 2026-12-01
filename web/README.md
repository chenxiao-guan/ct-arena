# web/ — Twinleaf slim fork (placeholder)

This directory will hold a slim, local fork of **Twinleaf**'s `ptcg-play-react` front end
(MIT), adapted to the `ct-ui/1` protocol served by `server/ct_arena`.

**Status: placeholder.** No upstream source is vendored yet and no `node_modules` is
committed. The directory currently exists so the fork lands in a known place and CI can
detect it.

> The working local hotseat page for now is
> `server/ct_arena/static/hotseat.html`, served at `/play`. This directory is reserved for
> the richer Twinleaf fork that will replace it later.

## Planned layout

```
web/
├── src/
│   ├── pages/TablePage            # board + seats, kept from upstream
│   ├── components/TablePromptLayer# ChooseCards / ChoosePokemon / ChoosePrize / …
│   ├── components/TableReplayControls
│   ├── components/ArenaSetupBar    # hotseat / human-vs-AI / AI-vs-AI + decks
│   ├── lib/socket.ts               # ct-ui/1 Socket.IO client
│   └── lib/fog.ts                  # per-seat view selection (no oracle in UI)
├── public/                        # no official card images, ever
├── package.json                   # added when vendored; CI then builds
└── ATTRIBUTION.md                 # upstream MIT notice
```

## What we keep / drop from upstream

| Keep | Drop |
| --- | --- |
| `TablePage`, board rendering | login guard / `ProtectedRoute` |
| `TablePromptLayer` interaction prompts | community, lobby, shop, admin routes |
| replay controls + snapshot/undo affordances | account, social, marketplace code |
| card/board visual language | any bundled official card art |

## Rules

- Do **not** upstream changes to Twinleaf; this is a local fork only.
- Preserve upstream MIT headers and `ATTRIBUTION.md` in every vendored file tree.
- Never commit `node_modules/`, build output, or official Pokémon card images.
- The browser only ever receives one seat's snapshot; the oracle view is server-side and
  disabled by default.
