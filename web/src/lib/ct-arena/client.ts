import type { EngineResponse, GameView } from '../game/types';
import {
  adaptSnapshotToGameView,
  buildMultiRetreatDecision,
  MULTI_RETREAT_SENTINEL,
} from './adapter';
import { ctCardCatalog } from './cardCatalog';
import type { CtAction, CtDeckIndexEntry, CtSnapshot } from './types';

export type PlayerControl = 'self' | 'agent';

export type CtStartOptions = {
  player1Control?: PlayerControl;
  player2Control?: PlayerControl;
  player1AgentId?: string;
  player2AgentId?: string;
  p0DeckName?: string;
  p1DeckName?: string;
  seed?: number;
};

export type SaveReplayResponse = {
  ok: boolean;
  file?: string;
  id?: string;
  error?: string;
};

const MAX_AI_STEPS_PER_TURN = 120;

async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      body?.error?.message ||
      body?.detail ||
      body?.error ||
      `${url}: ${response.status}`;
    throw new Error(typeof message === 'string' ? message : JSON.stringify(message));
  }
  return body as T;
}

class CtArenaClient {
  private matchId = '';
  private seatControls: [PlayerControl, PlayerControl] = ['self', 'agent'];
  private currentSeat = 0;
  private lastSnapshot: CtSnapshot | null = null;
  private lastPassActionIndex: number | undefined = undefined;
  private lastRetreatActions: CtAction[] = [];
  private lastGameView: GameView | null = null;

  get activeMatchId(): string {
    return this.matchId;
  }

  get isHotseat(): boolean {
    return this.seatControls[0] === 'self' && this.seatControls[1] === 'self';
  }

  get viewerSeat(): number {
    return this.currentSeat;
  }

  reset() {
    this.matchId = '';
    this.currentSeat = 0;
    this.lastSnapshot = null;
    this.lastPassActionIndex = undefined;
    this.lastRetreatActions = [];
    this.lastGameView = null;
  }

  async fetchDecks(): Promise<Array<{ id: string; name: string; size: number }>> {
    const data = await apiJson<{ decks: Record<string, CtDeckIndexEntry> }>('/api/v1/decks');
    const entries = Object.entries(data.decks ?? {});
    return entries
      .map(([name, info]) => ({
        id: name,
        name,
        size: info?.size ?? 60,
      }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }

  async fetchAgents(): Promise<Array<{ id: string; name: string }>> {
    const data = await apiJson<{ agents: string[] }>('/api/v1/agents');
    return (data.agents ?? []).map((id) => ({
      id,
      name: id,
    }));
  }

  async fetchExampleDeck(): Promise<string> {
    const data = await apiJson<{ text: string }>('/api/v1/decks/example');
    return data.text ?? '';
  }

  async parseDeckText(text: string): Promise<number[]> {
    const data = await apiJson<{ card_ids: number[] }>('/api/v1/decks/parse', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
    return data.card_ids;
  }

  async start(
    p0Deck: string | number[],
    p1Deck: string | number[],
    options: CtStartOptions = {},
  ): Promise<EngineResponse> {
    try {
      await ctCardCatalog.ensureLoaded();
      const p0Control: PlayerControl = options.player1Control ?? 'self';
      const p1Control: PlayerControl = options.player2Control ?? 'agent';
      this.seatControls = [p0Control, p1Control];

      const payload = {
        p0_deck: p0Deck,
        p1_deck: p1Deck,
        seed: options.seed ?? Math.floor(Math.random() * 1_000_000),
        p0_agent: p0Control === 'agent' ? options.player1AgentId || 'heuristic' : null,
        p1_agent: p1Control === 'agent' ? options.player2AgentId || 'heuristic' : null,
      };

      const initial = await apiJson<CtSnapshot>('/api/v1/matches', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      this.matchId = initial.match_id;
      return await this.advanceAndRender(initial);
    } catch (error) {
      return {
        ok: false,
        error: error instanceof Error ? error.message : String(error),
      };
    }
  }

  async select(_seq: number, indexes: number[]): Promise<EngineResponse> {
    if (!this.matchId || !this.lastSnapshot) {
      return { ok: false, error: 'No active match session.' };
    }

    // Multi-target retreat sentinel: open a client-side board choice over legal bench slots.
    if (indexes.length === 1 && indexes[0] === MULTI_RETREAT_SENTINEL && this.lastGameView && this.lastRetreatActions.length > 1) {
      const retreatDecision = buildMultiRetreatDecision(
        this.lastGameView,
        this.lastRetreatActions,
        this.lastSnapshot.seq + 0.5,
        this.currentSeat,
      );
      const nextView: GameView = {
        ...this.lastGameView,
        decision: retreatDecision,
      };
      this.lastGameView = nextView;
      return { ok: true, view: nextView, sessionId: this.matchId };
    }

    const actionIndex =
      indexes.length === 0 ? this.lastPassActionIndex : indexes[0];

    if (actionIndex === undefined || actionIndex < 0) {
      return { ok: false, error: 'No valid action index selected.' };
    }

    try {
      const next = await apiJson<CtSnapshot>(
        `/api/v1/matches/${encodeURIComponent(this.matchId)}/actions`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            seat: this.currentSeat,
            action: actionIndex,
          }),
        },
      );
      return await this.advanceAndRender(next);
    } catch (error) {
      return {
        ok: false,
        error: error instanceof Error ? error.message : String(error),
      };
    }
  }

  /**
   * Explicitly switch the fog-of-war seat view (useful in hotseat / AI-vs-AI).
   */
  async viewSeat(seat: number): Promise<EngineResponse> {
    if (!this.matchId) {
      return { ok: false, error: 'No active match session.' };
    }
    try {
      await ctCardCatalog.ensureLoaded();
      const snap = await apiJson<CtSnapshot>(
        `/api/v1/matches/${encodeURIComponent(this.matchId)}/view?seat=${seat}`,
      );
      return this.finalizeSnapshot(snap, []);
    } catch (error) {
      return {
        ok: false,
        error: error instanceof Error ? error.message : String(error),
      };
    }
  }

  /**
   * Step one AI action manually (used in AI vs AI mode if desired).
   */
  async stepAi(): Promise<EngineResponse> {
    if (!this.matchId || !this.lastSnapshot) {
      return { ok: false, error: 'No active match session.' };
    }
    try {
      const acting = Number(this.lastSnapshot.view.acting_player ?? 0);
      const next = await apiJson<CtSnapshot>(
        `/api/v1/matches/${encodeURIComponent(this.matchId)}/ai-step`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ seat: acting }),
        },
      );
      return this.finalizeSnapshot(next, []);
    } catch (error) {
      return {
        ok: false,
        error: error instanceof Error ? error.message : String(error),
      };
    }
  }

  private async advanceAndRender(initial: CtSnapshot): Promise<EngineResponse> {
    let snap = initial;
    const sequence: GameView[] = [];
    const hasHuman = this.seatControls[0] === 'self' || this.seatControls[1] === 'self';
    const preferredHumanSeat = this.seatControls[0] === 'self' ? 0 : 1;

    // Auto-advance AI seats when at least one human is playing, or advance a few steps in AI vs AI.
    const maxSteps = hasHuman ? MAX_AI_STEPS_PER_TURN : 60;
    let steps = 0;

    while (!snap.is_over && steps < maxSteps) {
      const acting = Number(snap.view.acting_player ?? 0);
      const isAgentTurn = this.seatControls[acting] === 'agent';

      // Auto-finish Setup ChooseBench (pending_kind === 2) when the acting human has no
      // Basic Pokemon left to bench (only `end_or_done` is legal).
      if (!isAgentTurn && snap.view.phase === 'Setup' && Number(snap.view.pending_kind) === 2) {
        const actingSnap =
          snap.seat === acting
            ? snap
            : await apiJson<CtSnapshot>(
                `/api/v1/matches/${encodeURIComponent(this.matchId)}/view?seat=${acting}`,
              );
        const acts = actingSnap.legal_actions ?? [];
        if (acts.length === 1 && (acts[0].kind === 'end_or_done' || acts[0].kind === 'pass')) {
          snap = await apiJson<CtSnapshot>(
            `/api/v1/matches/${encodeURIComponent(this.matchId)}/actions`,
            {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ seat: acting, action: acts[0].index }),
            },
          );
          steps += 1;
          continue;
        }
      }

      if (!isAgentTurn) {
        break;
      }
      // Record intermediate view from human's perspective for step playback
      const watchSeat = hasHuman ? (this.isHotseat ? this.currentSeat : preferredHumanSeat) : 0;
      if (steps > 0) {
        const intermediateSnap =
          snap.seat === watchSeat
            ? snap
            : await apiJson<CtSnapshot>(
                `/api/v1/matches/${encodeURIComponent(this.matchId)}/view?seat=${watchSeat}`,
              );
        const adapted = adaptSnapshotToGameView(intermediateSnap, ctCardCatalog);
        sequence.push({ ...adapted.gameView, decision: undefined });
      }

      snap = await apiJson<CtSnapshot>(
        `/api/v1/matches/${encodeURIComponent(this.matchId)}/ai-step`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ seat: acting }),
        },
      );
      steps += 1;
    }

    // Pick the right fog-of-war seat to render:
    // - Hotseat (self vs self): always fetch the currently acting seat so that player sees their hand & legal actions.
    // - Human vs AI: always view from the human seat.
    // - AI vs AI: view from seat 0.
    const acting = Number(snap.view.acting_player ?? 0);
    const desiredSeat = this.isHotseat
      ? acting
      : hasHuman
        ? preferredHumanSeat
        : 0;

    if (snap.seat !== desiredSeat) {
      snap = await apiJson<CtSnapshot>(
        `/api/v1/matches/${encodeURIComponent(this.matchId)}/view?seat=${desiredSeat}`,
      );
    }

    return this.finalizeSnapshot(snap, sequence);
  }

  private finalizeSnapshot(snap: CtSnapshot, sequence: GameView[]): EngineResponse {
    this.currentSeat = Number(snap.seat);
    this.lastSnapshot = snap;
    const adapted = adaptSnapshotToGameView(snap, ctCardCatalog);
    this.lastPassActionIndex = adapted.passActionIndex;
    this.lastRetreatActions = adapted.retreatActions;
    this.lastGameView = adapted.gameView;
    return {
      ok: true,
      view: adapted.gameView,
      sequence: sequence.length ? sequence : undefined,
      sessionId: this.matchId,
    };
  }
}

export const ctArenaClient = new CtArenaClient();
