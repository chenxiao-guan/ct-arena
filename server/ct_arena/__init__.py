"""ct-arena: product layer around the ct-engine deterministic PTCG engine."""

__version__ = "0.1.0"

#: Wire protocol emitted by the server and consumed by the web client.
PROTOCOL = "ct-ui/1"

__all__ = ["PROTOCOL", "__version__"]
