# Attribution

`web/` is a local fork of **[cabt-viewer](https://github.com/charlielockyer-rice/cabt-viewer)**
(Svelte 5 Pokémon TCG battle viewer), adapted to the `ct-ui/1` protocol served by
`server/ct_arena`.

- **Upstream repository**: <https://github.com/charlielockyer-rice/cabt-viewer>
- **Imported commit**: `5bfcc21e27289cd0bb40cc3e8efcbd083b6c8b3b`
- **License**: MIT (verbatim upstream license preserved in [LICENSE.upstream](./LICENSE.upstream))

## Changes from upstream

- Removed the CABT-specific local Python/Node bridge (`src/engine/*`).
- Added `src/lib/ct-arena/` (`types.ts`, `cardCatalog.ts`, `adapter.ts`, `client.ts`) to
  connect directly to `ct-arena`'s `/api/v1/*` endpoints and `ct-ui/1` snapshots.
- Enabled same-origin card art via `/api/v1/card-images/{card_id}` and preserved
  two-player hotseat (`Self vs Self`) along with `Self vs Agent` and `Agent vs Agent`.
