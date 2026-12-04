import { CabtAreaType, CabtOptionType, CabtSelectContext } from '../cabt/types';
import {
  PlayerType,
  SlotType,
  type AvailableAbilityStatus,
  type AvailableActionStatus,
  type AvailableActionsView,
  type BoardSlotRef,
  type CardView,
  type DecisionOptionView,
  type DecisionView,
  type GameView,
  type LogView,
  type PlayerView,
  type PokemonSlotView,
  type SeatView,
  targetFor,
} from '../game/types';
import { CtCardCatalog } from './cardCatalog';
import type { CtAction, CtLogEntry, CtSlot, CtSnapshot, CtView } from './types';

/**
 * Sentinel optionIndex emitted on `availableActions.active.retreat.optionIndex`
 * when multiple bench slots are legal retreat targets. Selecting it opens a
 * client-side board-click prompt over the legal `retreat_to_bench` options.
 */
export const MULTI_RETREAT_SENTINEL = -1000;

export const PENDING_LABELS: Record<number, string> = {
  1: 'Choose Active Pokemon',
  2: 'Choose Bench Pokemon',
  3: 'Mulligan — Extra Draw',
  4: 'Discard Cards from Hand',
  5: 'Draw Cards',
  6: 'Draw Up To Limit',
  7: 'Shuffle Deck',
  8: 'Shuffle Hand and Draw',
  9: 'Put Hand on Bottom of Deck',
  10: 'Discard Hand and Draw',
  11: 'Search Deck',
  12: 'Search Discard Pile',
  13: 'Look at Top of Deck',
  14: 'Choose from Top of Deck',
  15: 'Switch Opponent Active Pokemon',
  16: 'Choose Your Pokemon',
  17: 'Choose Evolution Target',
  18: 'Place Damage Counters',
  19: 'Move Damage Counters',
  20: 'Discard Energy from Play',
  21: 'Resolve Accumulated Damage',
  22: 'Choose Snipe Target',
  23: 'Discard Retreat Energy',
  24: 'Discard Bench to Limit',
  25: 'Take Prize Card',
  26: 'Promote New Active Pokemon',
  27: 'Resolving State',
  28: 'Finishing Turn',
};

const CARD_PICKER_PENDING_KINDS = new Set([1, 2, 4, 11, 12, 13, 14, 17, 20, 23]);
const OPPONENT_TARGET_PENDING_KINDS = new Set([15, 22]);

export type AdaptedSnapshot = {
  gameView: GameView;
  /** Action index to submit when a prompt submits an empty selection (Skip / Done). */
  passActionIndex?: number;
  /** Legal retreat_to_bench actions for multi-target retreat selection. */
  retreatActions: CtAction[];
};

export function parseWinner(raw: CtView['winner']): number | undefined {
  if (raw == null) return undefined;
  let value: number | undefined;
  if (typeof raw === 'number') {
    value = raw;
  } else if (typeof raw === 'object') {
    const inner = 'Winner' in raw ? raw.Winner : raw.winner;
    if (typeof inner === 'number') {
      value = inner;
    }
  }
  if (value === 0 || value === 1) return value;
  // ct-engine uses 2 for Draw; cabt-viewer uses 3 for Draw.
  if (value === 2) return 3;
  return undefined;
}

function decodeConditions(mask: number | undefined): string[] {
  if (!mask) return [];
  const out: string[] = [];
  if (mask & 1) out.push('ASLEEP');
  if (mask & 2) out.push('BURNED');
  if (mask & 4) out.push('CONFUSED');
  if (mask & 8) out.push('PARALYZED');
  if (mask & 16) out.push('POISONED');
  return out;
}

function makeEmptySlot(
  viewer: number,
  ownerIndex: number,
  slot: 'active' | 'bench',
  index: number,
): PokemonSlotView {
  return {
    ownerIndex,
    slot,
    index,
    target: targetFor(viewer, ownerIndex, slot === 'active' ? SlotType.ACTIVE : SlotType.BENCH, index),
    empty: true,
    cards: [],
    damage: 0,
    hp: 0,
    retreat: [],
    energy: [],
    tools: [],
    specialConditions: [],
  };
}

function adaptSlot(
  raw: CtSlot | null | undefined,
  viewer: number,
  ownerIndex: number,
  slot: 'active' | 'bench',
  index: number,
  catalog: CtCardCatalog,
): PokemonSlotView {
  if (!raw || !raw.occupied) {
    return makeEmptySlot(viewer, ownerIndex, slot, index);
  }
  const baseSerial = ownerIndex * 10000 + (slot === 'active' ? 100 : 200 + index * 20);
  const stackDefs = raw.pokemon_stack_defs?.length
    ? raw.pokemon_stack_defs
    : [raw.top_card_def];
  const cards = stackDefs.map((def, i) =>
    catalog.toCardView(def, { serial: baseSerial + i, playerIndex: ownerIndex }),
  );
  const pokemon = cards[cards.length - 1] ?? catalog.toCardView(raw.top_card_def, {
    serial: baseSerial,
    playerIndex: ownerIndex,
  });
  const energy = (raw.energy_defs ?? []).map((def, i) =>
    catalog.toCardView(def, { serial: baseSerial + 500 + i, playerIndex: ownerIndex }),
  );
  const tools = (raw.tool_defs ?? []).map((def, i) =>
    catalog.toCardView(def, { serial: baseSerial + 700 + i, playerIndex: ownerIndex }),
  );
  const retreat = Array.from(
    { length: Math.max(0, raw.retreat_cost ?? pokemon.retreat?.length ?? 0) },
    () => 'colorless',
  );
  return {
    ownerIndex,
    slot,
    index,
    target: targetFor(viewer, ownerIndex, slot === 'active' ? SlotType.ACTIVE : SlotType.BENCH, index),
    empty: false,
    pokemon,
    cards,
    damage: Number(raw.damage ?? 0),
    hp: Number(raw.max_hp || pokemon.hp || 0),
    retreat,
    energy,
    tools,
    specialConditions: decodeConditions(raw.conditions),
  };
}

function slotRefFromAction(
  action: CtAction,
  viewer: number,
  pendingKind: number,
): BoardSlotRef | undefined {
  const defaultOwner = OPPONENT_TARGET_PENDING_KINDS.has(pendingKind) ? 1 - viewer : viewer;
  const ownerIndex = action.target_player != null ? Number(action.target_player) : defaultOwner;

  if (action.bench_index != null) {
    return { ownerIndex, slot: 'bench', index: Number(action.bench_index) };
  }
  if (action.slot_index != null) {
    const idx = Number(action.slot_index);
    if (idx === 0) {
      return { ownerIndex, slot: 'active', index: 0 };
    }
    return { ownerIndex, slot: 'bench', index: idx - 1 };
  }
  return undefined;
}

function cardAtBoardRef(players: PlayerView[], ref: BoardSlotRef | undefined): CardView | undefined {
  if (!ref) return undefined;
  const player = players[ref.ownerIndex];
  if (!player) return undefined;
  if (ref.slot === 'active') return player.active.pokemon;
  return player.bench[ref.index]?.pokemon;
}

function ensureAbilityPower(slot: PokemonSlotView | undefined, abilityName: string) {
  if (!slot?.pokemon) return;
  const existing = slot.pokemon.powers ?? [];
  if (!existing.some((p) => p.name === abilityName)) {
    slot.pokemon = {
      ...slot.pokemon,
      powers: [...existing, { name: abilityName, powerType: 'Ability' }],
    };
  }
}

function extractAbilityName(action: CtAction): string {
  const label = (action.label ?? '').trim();
  const match = label.match(/^(?:Use\s+Ability:\s*|Ability:\s*|Use\s+)(.+?)(?:\s+on\s+.+)?$/i);
  return match ? match[1].trim() : label || 'Use Ability';
}

function buildAvailableActions(
  player: PlayerView,
  actions: CtAction[],
  isMain: boolean,
): { availableActions: AvailableActionsView; retreatActions: CtAction[] } {
  const retreatActions = isMain
    ? actions.filter((a) => a.kind === 'retreat_to_bench')
    : [];

  const activeAttacks: AvailableActionStatus[] = [];
  const attackMap = new Map<number, CtAction>();
  if (isMain) {
    for (const action of actions) {
      if (action.kind === 'attack' && action.attack_index != null) {
        attackMap.set(Number(action.attack_index), action);
      }
    }
  }

  const printedAttacks = player.active.pokemon?.attacks ?? [];
  for (let i = 0; i < printedAttacks.length; i++) {
    const act = attackMap.get(i);
    activeAttacks.push({
      name: printedAttacks[i].name,
      legal: !!act,
      optionIndex: act?.index,
    });
  }
  // If engine exposes an attack not in printed list, still surface it.
  for (const [attackIdx, act] of attackMap.entries()) {
    if (attackIdx >= printedAttacks.length) {
      const name = act.label?.replace(/^Attack:\s*/i, '') || `Attack ${attackIdx + 1}`;
      if (player.active.pokemon) {
        player.active.pokemon = {
          ...player.active.pokemon,
          attacks: [...(player.active.pokemon.attacks ?? []), { name }],
        };
      }
      activeAttacks.push({ name, legal: true, optionIndex: act.index });
    }
  }

  const activeAbilities: AvailableAbilityStatus[] = [];
  const benchAbilityMap = new Map<number, AvailableAbilityStatus[]>();

  if (isMain) {
    for (const action of actions) {
      if (action.kind !== 'use_ability') continue;
      const abilityName = extractAbilityName(action);
      const slotIndex = action.slot_index != null ? Number(action.slot_index) : 0;
      if (slotIndex === 0) {
        ensureAbilityPower(player.active, abilityName);
        activeAbilities.push({ name: abilityName, legal: true, optionIndex: action.index });
      } else {
        const benchIdx = slotIndex - 1;
        ensureAbilityPower(player.bench[benchIdx], abilityName);
        const list = benchAbilityMap.get(benchIdx) ?? [];
        list.push({ name: abilityName, legal: true, optionIndex: action.index });
        benchAbilityMap.set(benchIdx, list);
      }
    }
  }

  const retreatTargets = retreatActions
    .map((a) => (a.bench_index != null ? Number(a.bench_index) : -1))
    .filter((idx) => idx >= 0);

  const retreatOptionIndex =
    retreatActions.length === 1
      ? retreatActions[0].index
      : retreatActions.length > 1
        ? MULTI_RETREAT_SENTINEL
        : undefined;

  return {
    availableActions: {
      active: {
        attacks: activeAttacks,
        abilities: activeAbilities,
        retreat: {
          legal: retreatActions.length > 0,
          targets: retreatTargets,
          optionIndex: retreatOptionIndex,
        },
      },
      bench: player.bench.map((slot) => ({
        index: slot.index,
        abilities: benchAbilityMap.get(slot.index) ?? [],
      })),
    },
    retreatActions,
  };
}

function buildDecision(
  snapshot: CtSnapshot,
  players: PlayerView[],
  catalog: CtCardCatalog,
): { decision?: DecisionView; passActionIndex?: number } {
  const view = snapshot.view;
  const viewer = Number(snapshot.seat);
  const actions = snapshot.legal_actions ?? snapshot.actions ?? [];

  if (snapshot.is_over || view.acting_player !== viewer || actions.length === 0) {
    return {};
  }

  const pendingKind = Number(view.pending_kind ?? 0);
  const isMain = pendingKind === 0 && view.phase !== 'Setup';

  if (isMain) {
    const options: DecisionOptionView[] = actions.map((action) => {
      const label = action.label || `${action.kind} #${action.index}`;
      if (action.kind === 'end_or_done' || action.kind === 'pass') {
        return {
          index: action.index,
          type: CabtOptionType.END,
          label,
        };
      }
      if (action.kind === 'use_stadium') {
        return {
          index: action.index,
          type: CabtOptionType.PLAY,
          area: CabtAreaType.STADIUM,
          label,
        };
      }
      if (action.kind === 'play_hand_on_slot' && action.hand_index != null) {
        const handIndex = Number(action.hand_index);
        const boardTarget = slotRefFromAction(action, viewer, 0);
        const handCard = players[viewer]?.hand[handIndex] ?? catalog.toCardView(action.card_def);
        return {
          index: action.index,
          type: CabtOptionType.PLAY,
          label,
          card: handCard,
          hand: { playerIndex: viewer, handIndex },
          boardTarget,
          boardTargetCard: cardAtBoardRef(players, boardTarget),
        };
      }
      if (
        (action.kind === 'select_hand' ||
          action.kind === 'play_card' ||
          action.kind === 'attach_energy' ||
          action.kind === 'evolve') &&
        action.hand_index != null
      ) {
        const handIndex = Number(action.hand_index);
        const handCard = players[viewer]?.hand[handIndex] ?? catalog.toCardView(action.card_def);
        const boardTarget = slotRefFromAction(action, viewer, 0);
        return {
          index: action.index,
          type: CabtOptionType.PLAY,
          label,
          card: handCard,
          hand: { playerIndex: viewer, handIndex },
          boardTarget,
          boardTargetCard: cardAtBoardRef(players, boardTarget),
        };
      }
      if (action.kind === 'attack') {
        return {
          index: action.index,
          type: CabtOptionType.ATTACK,
          label,
          attackName: label.replace(/^Attack:\s*/i, ''),
        };
      }
      if (action.kind === 'use_ability') {
        return {
          index: action.index,
          type: CabtOptionType.SKILL,
          label,
          abilityName: extractAbilityName(action),
        };
      }
      const board = slotRefFromAction(action, viewer, 0);
      return {
        index: action.index,
        type: CabtOptionType.CARD,
        label,
        card: action.card_def != null ? catalog.toCardView(action.card_def) : undefined,
        board,
        boardCard: cardAtBoardRef(players, board),
      };
    });

    return {
      decision: {
        seq: snapshot.seq,
        seat: viewer,
        kind: 'main',
        context: CabtSelectContext.MAIN,
        message: 'Main Phase',
        min: 1,
        max: 1,
        options,
      },
    };
  }

  // Non-main prompt (setup or pending effect).
  const passCandidate = actions.find(
    (a) => a.kind === 'end_or_done' || a.kind === 'pass',
  );
  const nonPassActions = passCandidate
    ? actions.filter((a) => a.index !== passCandidate.index)
    : actions;
  const usePassAsSkip = !!passCandidate && nonPassActions.length > 0;
  const visibleActions = usePassAsSkip ? nonPassActions : actions;

  const message =
    PENDING_LABELS[pendingKind] ||
    snapshot.prompt?.prompt_type ||
    snapshot.pending?.kind ||
    'Choose an option';

  // Prize picker
  if (pendingKind === 25 || visibleActions.every((a) => a.kind === 'select_prize')) {
    const faceUp = view.my_face_up_prizes ?? [];
    const options: DecisionOptionView[] = visibleActions.map((action, idx) => {
      const prizeIdx = action.prize_index != null ? Number(action.prize_index) : idx;
      const revealedDef = faceUp[prizeIdx] ?? action.card_def ?? null;
      return {
        index: action.index,
        type: CabtOptionType.CARD,
        area: CabtAreaType.PRIZE,
        label: action.label || `Prize ${prizeIdx + 1}`,
        card: revealedDef != null ? catalog.toCardView(revealedDef) : undefined,
      };
    });
    return {
      decision: {
        seq: snapshot.seq,
        seat: viewer,
        kind: 'choose-prize',
        context: CabtSelectContext.TO_HAND,
        message,
        min: usePassAsSkip ? 0 : 1,
        max: 1,
        remaining: snapshot.pending?.remaining,
        options,
      },
      passActionIndex: usePassAsSkip ? passCandidate.index : undefined,
    };
  }

  // Build options with board/card metadata
  const options: DecisionOptionView[] = visibleActions.map((action) => {
    const label = action.label || `${action.kind} #${action.index}`;
    const card =
      action.card_def != null
        ? catalog.toCardView(action.card_def)
        : action.hand_index != null
          ? players[viewer]?.hand[Number(action.hand_index)]
          : undefined;
    const isProduct = action.kind === 'play_hand_on_slot' && action.hand_index != null;
    const boardRef = slotRefFromAction(action, viewer, pendingKind);

    if (isProduct) {
      return {
        index: action.index,
        type: CabtOptionType.PLAY,
        label,
        card,
        hand: { playerIndex: viewer, handIndex: Number(action.hand_index) },
        boardTarget: boardRef,
        boardTargetCard: cardAtBoardRef(players, boardRef),
      };
    }

    const isAttachedEnergy =
      action.kind === 'select_active_energy' ||
      action.energy_index != null ||
      pendingKind === 20 ||
      pendingKind === 23;

    if (isAttachedEnergy && boardRef) {
      return {
        index: action.index,
        type: CabtOptionType.ENERGY_CARD,
        label,
        card,
        board: boardRef,
        boardCard: cardAtBoardRef(players, boardRef),
        attached: true,
        attachedIndex: action.energy_index != null ? Number(action.energy_index) : undefined,
      };
    }

    return {
      index: action.index,
      type: card ? CabtOptionType.CARD : CabtOptionType.NUMBER,
      label,
      card,
      board: boardRef,
      boardCard: cardAtBoardRef(players, boardRef),
    };
  });

  const hasCards = options.some((o) => !!o.card);
  const allBoardSlots =
    options.length > 0 &&
    options.every((o) => !!o.board && !o.attached) &&
    !CARD_PICKER_PENDING_KINDS.has(pendingKind);

  const kind: DecisionView['kind'] =
    hasCards && !allBoardSlots && (CARD_PICKER_PENDING_KINDS.has(pendingKind) || !options.every((o) => o.board))
      ? 'choose-cards'
      : 'choose-option';

  const remainingKind: DecisionView['remainingKind'] =
    pendingKind === 18 || pendingKind === 19
      ? 'damage'
      : pendingKind === 20 || pendingKind === 23
        ? 'energy'
        : undefined;

  return {
    decision: {
      seq: snapshot.seq,
      seat: viewer,
      kind,
      context: CabtSelectContext.EFFECT_TARGET,
      message,
      min: usePassAsSkip ? 0 : 1,
      max: 1,
      remaining: snapshot.pending?.remaining,
      remainingKind,
      options,
    },
    passActionIndex: usePassAsSkip ? passCandidate.index : undefined,
  };
}

function adaptLogs(entries: CtLogEntry[] | undefined): LogView[] {
  if (!entries?.length) return [];
  return entries.map((entry, idx) => {
    const seatPrefix = entry.seat != null ? `P${entry.seat + 1}` : '';
    const turnPrefix = entry.turn != null ? `T${entry.turn}` : '';
    const prefix = [turnPrefix, seatPrefix].filter(Boolean).join(' · ');
    const body = entry.label || entry.text || entry.event || entry.kind || 'Event';
    return {
      id: entry.seq ?? idx + 1,
      message: prefix ? `[${prefix}] ${body}` : body,
      client: entry.seat,
    };
  });
}

export function buildMultiRetreatDecision(
  gameView: GameView,
  retreatActions: CtAction[],
  seq: number,
  seat: number,
): DecisionView {
  const options: DecisionOptionView[] = retreatActions.map((action) => {
    const benchIndex = action.bench_index != null ? Number(action.bench_index) : 0;
    const board: BoardSlotRef = { ownerIndex: seat, slot: 'bench', index: benchIndex };
    const boardCard = gameView.players[seat]?.bench[benchIndex]?.pokemon;
    return {
      index: action.index,
      type: CabtOptionType.CARD,
      label: action.label || `Retreat to ${boardCard?.name ?? `Bench ${benchIndex + 1}`}`,
      card: boardCard,
      board,
      boardCard,
    };
  });
  return {
    seq,
    seat,
    kind: 'choose-option',
    context: CabtSelectContext.SWITCH,
    message: 'Choose Bench Pokemon to switch in',
    min: 1,
    max: 1,
    options,
  };
}

export function adaptSnapshotToGameView(
  snapshot: CtSnapshot,
  catalog: CtCardCatalog,
): AdaptedSnapshot {
  const view = snapshot.view;
  const viewer = Number(snapshot.seat);
  const opponent = 1 - viewer;
  const actions = snapshot.legal_actions ?? snapshot.actions ?? [];

  const seatDescriptors = snapshot.seats ?? [];
  const seats: SeatView[] = [0, 1].map((idx) => {
    const desc = seatDescriptors.find((s) => (s.index ?? s.seat) === idx) ?? seatDescriptors[idx];
    const control = desc?.kind === 'agent' ? 'agent' : 'self';
    const name =
      desc?.name ||
      (control === 'agent' && desc?.agent_id ? `AI (${desc.agent_id})` : `Player ${idx + 1}`);
    return { control, name };
  });

  const stadiumCard =
    view.stadium_def != null ? catalog.toCardView(view.stadium_def, { serial: 90000 }) : undefined;
  const stadiumOwner = view.stadium_owner ?? viewer;

  const myBenchLimit = Math.max(5, Number(view.my_bench_limit ?? 5));
  const oppBenchLimit = Math.max(5, Number(view.opp_bench_limit ?? 5));

  const myBench: PokemonSlotView[] = Array.from({ length: myBenchLimit }, (_, i) =>
    adaptSlot(view.my_bench?.[i], viewer, viewer, 'bench', i, catalog),
  );
  const oppBench: PokemonSlotView[] = Array.from({ length: oppBenchLimit }, (_, i) =>
    adaptSlot(view.opp_bench?.[i], viewer, opponent, 'bench', i, catalog),
  );

  const myHand = (view.my_hand ?? []).map((def, i) =>
    catalog.toCardView(def, { serial: viewer * 10000 + 2000 + i, playerIndex: viewer }),
  );
  const oppHand: CardView[] = Array.from({ length: Math.max(0, Number(view.opp_hand_count ?? 0)) }, (_, i) => ({
    name: 'Unknown',
    fullName: 'Unknown',
    serial: opponent * 10000 + 2000 + i,
    playerIndex: opponent,
  }));

  const myDiscard = (view.my_discard ?? []).map((def, i) =>
    catalog.toCardView(def, { serial: viewer * 10000 + 4000 + i, playerIndex: viewer }),
  );
  const oppDiscard = (view.opp_discard ?? []).map((def, i) =>
    catalog.toCardView(def, { serial: opponent * 10000 + 4000 + i, playerIndex: opponent }),
  );

  const myLostZone = (view.my_lost_zone ?? []).map((def, i) =>
    catalog.toCardView(def, { serial: viewer * 10000 + 5000 + i, playerIndex: viewer }),
  );
  const oppLostZone = (view.opp_lost_zone ?? []).map((def, i) =>
    catalog.toCardView(def, { serial: opponent * 10000 + 5000 + i, playerIndex: opponent }),
  );

  const myPlayer: PlayerView = {
    index: viewer,
    id: viewer,
    name: seats[viewer]?.name ?? `Player ${viewer + 1}`,
    hand: myHand,
    deckCount: Number(view.my_deck_count ?? 0),
    discard: myDiscard,
    lostZone: myLostZone,
    stadium: stadiumCard && stadiumOwner === viewer ? [stadiumCard] : [],
    playZone: [],
    prizesLeft: Number(view.my_prizes_left ?? 0),
    active: adaptSlot(view.my_active, viewer, viewer, 'active', 0, catalog),
    bench: myBench,
    playableCardIds: [],
  };

  const oppPlayer: PlayerView = {
    index: opponent,
    id: opponent,
    name: seats[opponent]?.name ?? `Player ${opponent + 1}`,
    hand: oppHand,
    deckCount: Number(view.opp_deck_count ?? 0),
    discard: oppDiscard,
    lostZone: oppLostZone,
    stadium: stadiumCard && stadiumOwner === opponent ? [stadiumCard] : [],
    playZone: [],
    prizesLeft: Number(view.opp_prizes_left ?? 0),
    active: adaptSlot(view.opp_active, viewer, opponent, 'active', 0, catalog),
    bench: oppBench,
    playableCardIds: [],
  };

  const players: PlayerView[] = [
    viewer === 0 ? myPlayer : oppPlayer,
    viewer === 1 ? myPlayer : oppPlayer,
  ];

  const pendingKind = Number(view.pending_kind ?? 0);
  const isMain = !snapshot.is_over && pendingKind === 0 && view.phase !== 'Setup' && view.acting_player === viewer;
  const { availableActions, retreatActions } = buildAvailableActions(myPlayer, actions, isMain);
  myPlayer.availableActions = availableActions;

  const { decision, passActionIndex } = buildDecision(snapshot, players, catalog);

  if (decision?.kind === 'main') {
    const playable = new Set<number>();
    for (const opt of decision.options) {
      if (opt.hand && opt.card?.id != null) {
        playable.add(opt.card.id);
      }
    }
    myPlayer.playableCardIds = [...playable];
  }

  const isOver = Boolean(snapshot.is_over || view.phase === 'Finished');
  const phase = isOver ? 7 : view.phase === 'Setup' ? 1 : 2;
  const phaseLabel = isOver ? 'Finished' : view.phase === 'Setup' ? 'Setup' : 'Player Turn';
  const winner = parseWinner(snapshot.result?.winner ?? view.winner);

  const gameView: GameView = {
    ready: true,
    phase,
    phaseLabel,
    turn: Number(view.turn ?? 0),
    activePlayerIndex: Number(view.active_player ?? 0),
    activePlayerId: Number(view.active_player ?? 0),
    winner,
    players,
    decision,
    seats,
    turnSeat: Number(view.active_player ?? 0),
    logs: adaptLogs(snapshot.log),
    actionTimeline: [],
    events: [],
  };

  return {
    gameView,
    passActionIndex,
    retreatActions,
  };
}
