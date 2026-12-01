# Attribution

`web/` is intended to contain a slim, local fork of the **Twinleaf** `ptcg-play-react`
front end. Twinleaf is distributed under the **MIT License**; we do not submit our
changes upstream.

At the time this skeleton was created, no upstream source had been vendored, so the
verbatim upstream `LICENSE` text and copyright line are not yet reproduced here. When the
fork is imported:

1. Copy the upstream `LICENSE` to `web/LICENSE.upstream` **verbatim**.
2. Record the upstream repository URL and the exact commit/tag imported in
   `web/VENDORED.md`.
3. Keep upstream copyright headers in every vendored file that carried one.
4. Review `web/README.md` for the keep/drop list before deleting routes.

Twinleaf project site: <https://twinleaf.gg>

## No card art

This repository does not bundle, mirror, or hotlink official Pokémon card images. The UI
uses upstream's abstract card/board placeholders and data from the engine's card database.
Any card art must be supplied by the operator under their own license.
