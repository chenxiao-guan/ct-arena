"""FastAPI application factory and REST surface."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import PROTOCOL, __version__
from .agents import AgentRegistry, default_registry
from .cards import card_catalog
from .decks import (
    EXAMPLE_DECKLIST,
    builtin_deck_index,
    deck_label,
    parse_decklist_with_remaps,
    resolve_deck,
)
from .engine import GameFactory, engine_info, load_game_factory
from .errors import ArenaError, OracleDisabled
from .images import load as load_image
from .match import Match, MatchRegistry, Seat, new_match_id
from .protocol import build_event_log
from .settings import Settings

STATIC_DIR = Path(__file__).resolve().parent / "static"
WEB_DIST_DIR = Path(__file__).resolve().parents[2] / "web" / "dist"


class CreateMatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    p0_deck: str | list[int] = Field(description="Built-in deck name or 60 card ids")
    p1_deck: str | list[int] = Field(description="Built-in deck name or 60 card ids")
    seed: int = Field(default=0, ge=0, le=2**63 - 1)
    p0_agent: str | None = Field(default=None, description="Agent id for seat 0")
    p1_agent: str | None = Field(default=None, description="Agent id for seat 1")


class ActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seat: int = Field(ge=0, le=1)
    action: int = Field(ge=0)


class AiStepRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seat: int = Field(ge=0, le=1)


class ParseDeckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=20000)


SeatQuery = Annotated[int, Query(ge=0, le=1, description="Viewing/acting seat")]


def _factory_for(app: FastAPI) -> GameFactory:
    factory = getattr(app.state, "game_factory", None)
    if factory is None:
        factory = load_game_factory()
        app.state.game_factory = factory
    return factory


def create_app(
    settings: Settings | None = None,
    *,
    game_factory: GameFactory | None = None,
    registry: MatchRegistry | None = None,
    agents: AgentRegistry | None = None,
) -> FastAPI:
    """Build the FastAPI app.

    ``game_factory``/``agents`` are injection points for tests and alternate engine
    builds; production uses the lazy ``ct_engine`` loader.
    """
    settings = settings or Settings.from_env()
    app = FastAPI(
        title="ct-arena",
        version=__version__,
        description="HTTP + Socket.IO product layer for the ct-engine PTCG engine.",
    )
    app.state.settings = settings
    app.state.game_factory = game_factory
    app.state.registry = registry or MatchRegistry(max_matches=settings.max_matches)
    app.state.agents = agents or default_registry()

    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(ArenaError)
    async def arena_error_handler(_request: Request, exc: ArenaError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.get("/", include_in_schema=False)
    def index() -> RedirectResponse:
        return RedirectResponse(url="/play")

    @app.get("/play", include_in_schema=False)
    def play_page() -> FileResponse:
        web_index = WEB_DIST_DIR / "index.html"
        if web_index.exists():
            return FileResponse(web_index)
        page = STATIC_DIR / "hotseat.html"
        if not page.exists():
            raise HTTPException(status_code=500, detail="web frontend build is missing")
        return FileResponse(page)

    if (WEB_DIST_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=WEB_DIST_DIR / "assets"), name="web-assets")
    if (WEB_DIST_DIR / "game-logs").is_dir():
        app.mount("/game-logs", StaticFiles(directory=WEB_DIST_DIR / "game-logs"), name="web-game-logs")
    if (WEB_DIST_DIR / "agents").is_dir():
        app.mount("/agents", StaticFiles(directory=WEB_DIST_DIR / "agents"), name="web-agents")

    # Legacy static assets (fonts, card-images.json).
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/healthz")
    def healthz() -> dict[str, Any]:
        engine = engine_info()
        injected = app.state.game_factory is not None
        return {
            "status": "ok" if (engine["available"] or injected) else "degraded",
            "engine": engine,
            "engine_injected": injected,
            "protocol": PROTOCOL,
        }

    @app.get("/readyz")
    def readyz() -> JSONResponse:
        engine = engine_info()
        ready = engine["available"] or app.state.game_factory is not None
        return JSONResponse(
            status_code=200 if ready else 503,
            content={"ready": ready, "engine": engine},
        )

    @app.get("/api/v1/version")
    def version() -> dict[str, Any]:
        info = engine_info()
        return {
            "ct_arena": __version__,
            "protocol": PROTOCOL,
            "ct_engine": info["version"],
            "engine_available": info["available"],
        }

    @app.get("/api/v1/decks")
    def decks() -> dict[str, Any]:
        return {"decks": builtin_deck_index()}

    @app.get("/api/v1/agents")
    def list_agents() -> dict[str, Any]:
        return {"agents": app.state.agents.ids()}

    @app.get("/api/v1/cards")
    def list_cards(request: Request, response: Response) -> dict[str, Any]:
        catalog = getattr(request.app.state, "cards", None)
        if catalog is None:
            catalog = card_catalog(request.app.state.settings.image_proxy)
            request.app.state.cards = catalog
        response.headers["Cache-Control"] = "public, max-age=60"
        return {"cards": catalog}

    @app.get("/api/v1/card-images/{card_id}", include_in_schema=False)
    def card_image(
        card_id: int,
        request: Request,
        size: Annotated[str, Query(pattern="^(low|high)$")] = "low",
    ) -> FileResponse:
        """Proxy card art through the arena, caching it on first use.

        Clients hit this instead of the public CDN, so a blocked or throttled
        ``assets.tcgdex.net`` no longer breaks the board. Returns 404 when the card has no
        public art (custom/fictional cards) or the upstream fetch failed.
        """
        settings = request.app.state.settings
        if not settings.image_proxy:
            raise HTTPException(status_code=404, detail="card image proxy is disabled")
        path = load_image(card_id, size, settings.image_cache_path())
        if path is None:
            raise HTTPException(status_code=404, detail="card image unavailable")
        return FileResponse(
            path,
            media_type="image/webp",
            headers={"cache-control": "public, max-age=31536000, immutable"},
        )

    @app.get("/api/v1/decks/example")
    def example_deck() -> dict[str, Any]:
        return {"text": EXAMPLE_DECKLIST}

    @app.post("/api/v1/decks/parse")
    def parse_deck(body: ParseDeckRequest) -> dict[str, Any]:
        card_ids, remapped = parse_decklist_with_remaps(body.text)
        return {"card_ids": card_ids, "count": len(card_ids), "remapped": remapped}

    @app.get("/api/v1/matches")
    def list_matches() -> dict[str, Any]:
        return {"matches": app.state.registry.summaries()}

    @app.post("/api/v1/matches", status_code=201)
    def create_match(body: CreateMatchRequest) -> dict[str, Any]:
        deck_p0 = resolve_deck(body.p0_deck)
        deck_p1 = resolve_deck(body.p1_deck)

        agent_ids: dict[int, str | None] = {0: body.p0_agent, 1: body.p1_agent}
        seats = tuple(
            Seat(index=seat, kind="agent" if agent_ids[seat] else "human", agent_id=agent_ids[seat])
            for seat in (0, 1)
        )
        agent_instances = {
            seat.index: app.state.agents.create(seat.agent_id)
            for seat in seats
            if seat.kind == "agent" and seat.agent_id is not None
        }

        game = _factory_for(app)(deck_p0, deck_p1, body.seed)
        match = Match(
            id=new_match_id(),
            game=game,
            seed=body.seed,
            seats=seats,  # type: ignore[arg-type]
            agents=agent_instances,
            p0_deck=deck_label(body.p0_deck),
            p1_deck=deck_label(body.p1_deck),
        )
        app.state.registry.add(match)
        return match.snapshot(0)

    @app.get("/api/v1/matches/{match_id}")
    def get_match(match_id: str) -> dict[str, Any]:
        return app.state.registry.get(match_id).summary()

    @app.get("/api/v1/matches/{match_id}/view")
    def get_view(match_id: str, seat: SeatQuery) -> dict[str, Any]:
        return app.state.registry.get(match_id).snapshot(seat)

    @app.get("/api/v1/matches/{match_id}/legal")
    def get_legal(match_id: str, seat: SeatQuery) -> dict[str, Any]:
        match = app.state.registry.get(match_id)
        return {"match_id": match.id, "seat": seat, "legal_actions": match.legal_actions(seat)}

    @app.get("/api/v1/matches/{match_id}/events")
    def get_events(match_id: str, seat: SeatQuery) -> dict[str, Any]:
        match = app.state.registry.get(match_id)
        return build_event_log(match_id=match.id, seat=seat, events=match.events(seat))

    @app.get("/api/v1/matches/{match_id}/log")
    def get_log(match_id: str, seat: SeatQuery) -> dict[str, Any]:
        match = app.state.registry.get(match_id)
        return {
            "protocol": PROTOCOL,
            "match_id": match.id,
            "seat": seat,
            "entries": match.visible_log(seat),
        }

    @app.post("/api/v1/matches/{match_id}/actions")
    def submit_action(match_id: str, body: ActionRequest) -> dict[str, Any]:
        return app.state.registry.get(match_id).submit(body.seat, body.action)

    @app.post("/api/v1/matches/{match_id}/ai-step")
    def ai_step(match_id: str, body: AiStepRequest) -> dict[str, Any]:
        return app.state.registry.get(match_id).ai_step(body.seat)

    @app.get("/api/v1/matches/{match_id}/oracle")
    def oracle(match_id: str, seat: SeatQuery) -> dict[str, Any]:
        if not settings.allow_omniscient:
            raise OracleDisabled(
                "omniscient view is disabled; set CT_ARENA_ALLOW_OMNISCIENT=1 for local analysis"
            )
        match = app.state.registry.get(match_id)
        return {
            "protocol": PROTOCOL,
            "match_id": match.id,
            "seat": seat,
            "view": match.oracle(seat),
        }

    @app.delete("/api/v1/matches/{match_id}")
    def delete_match(match_id: str) -> dict[str, Any]:
        app.state.registry.delete(match_id)
        return {"deleted": match_id}

    return app
