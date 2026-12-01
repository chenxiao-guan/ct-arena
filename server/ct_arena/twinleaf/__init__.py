"""Twinleaf (ptcg-play-react) compatibility layer.

`ct_arena.twinleaf.adapter` maps a ct-ui/1 snapshot to the public-state shape the
fork renders; `ct_arena.twinleaf.prompts` maps the engine's `pending_kind` codes to
Twinleaf prompt types.

This is a draft: the authoritative ptcg-server `StateSerializer` schema still has to
be harvested (ct-engine#6, section B).
"""

__all__ = ["adapter", "prompts"]
