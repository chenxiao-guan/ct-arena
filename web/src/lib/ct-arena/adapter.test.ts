import { describe, expect, it } from 'vitest';
import { CabtOptionType } from '../cabt/types';
import {
  adaptSnapshotToGameView,
  buildMultiRetreatDecision,
  MULTI_RETREAT_SENTINEL,
  parseWinner,
} from './adapter';
import { CtCardCatalog } from './cardCatalog';
import type { CtCardData, CtSnapshot } from './types';

const SAMPLE_CARDS: CtCardData[] = [
  {
    id: 1,
    name: 'Basic Fire Energy',
    kind: 2,
    trainer_kind: null,
    stage: 0,
    evolves_from: null,
    energy_type: 1,
    hp: 0,
    weakness: null,
    resistance: null,
    retreat_cost: 0,
    prize_value: 0,
    attacks: [],
    image: '/api/v1/card-images/1',
  },
  {
    id: 10,
    name: 'Charmander',
    kind: 0,
    trainer_kind: null,
    stage: 0,
    evolves_from: null,
    energy_type: 1,
    hp: 70,
    weakness: 2,
    resistance: null,
    retreat_cost: 1,
    prize_value: 1,
    attacks: [{ name: 'Ember', cost: [1], damage: 30, extra: 'None' }],
    image: '/api/v1/card-images/10',
  },
  {
    id: 11,
    name: 'Pidgey',
    kind: 0,
    trainer_kind: null,
    stage: 0,
    evolves_from: null,
    energy_type: 9,
    hp: 60,
    weakness: 3,
    resistance: 5,
    retreat_cost: 1,
    prize_value: 1,
    attacks: [{ name: 'Gust', cost: [9], damage: 10, extra: 'None' }],
  },
  {
    id: 20,
    name: 'Arven',
    kind: 1,
    trainer_kind: 1,
    stage: 0,
    evolves_from: null,
    energy_type: 9,
    hp: 0,
    weakness: null,
    resistance: null,
    retreat_cost: 0,
    prize_value: 0,
    attacks: [],
  },
];

function makeBaseSnapshot(overrides: Partial<CtSnapshot> = {}): CtSnapshot {
  return {
    protocol: 'ct-ui/1',
    match_id: 'match-1',
    seat: 0,
    seq: 5,
    mode: 'human_vs_human',
    is_over: false,
    result: null,
    seats: [
      { index: 0, kind: 'human' },
      { index: 1, kind: 'human' },
    ],
    view: {
      viewer: 0,
      turn: 3,
      phase: 'PlayerTurn',
      active_player: 0,
      acting_player: 0,
      winner: null,
      pending_kind: 0,
      pending_is_mine: false,
      stadium_def: null,
      my_hand: [1, 20],
      my_deck_count: 45,
      my_discard: [],
      my_prizes_left: 6,
      my_active: {
        occupied: true,
        top_card_def: 10,
        pokemon_stack_defs: [10],
        energy_defs: [1],
        tool_defs: [],
        damage: 20,
        max_hp: 70,
        conditions: 0,
        retreat_cost: 1,
      },
      my_bench: [
        {
          occupied: true,
          top_card_def: 11,
          pokemon_stack_defs: [11],
          energy_defs: [],
          tool_defs: [],
          damage: 0,
          max_hp: 60,
          conditions: 0,
          retreat_cost: 1,
        },
        {
          occupied: true,
          top_card_def: 11,
          pokemon_stack_defs: [11],
          energy_defs: [],
          tool_defs: [],
          damage: 0,
          max_hp: 60,
          conditions: 0,
          retreat_cost: 1,
        },
      ],
      my_bench_limit: 5,
      opp_hand_count: 5,
      opp_deck_count: 47,
      opp_discard: [],
      opp_prizes_left: 6,
      opp_active: {
        occupied: true,
        top_card_def: 11,
        pokemon_stack_defs: [11],
        energy_defs: [],
        tool_defs: [],
        damage: 0,
        max_hp: 60,
        conditions: 0,
        retreat_cost: 1,
      },
      opp_bench: [],
      opp_bench_limit: 5,
    },
    legal_actions: [
      { index: 0, kind: 'end_or_done', label: 'End turn' },
      { index: 64, kind: 'select_hand', label: 'Play Arven', hand_index: 1, card_def: 20 },
      {
        index: 100,
        kind: 'play_hand_on_slot',
        label: 'Attach Basic Fire Energy to Charmander',
        hand_index: 0,
        slot_index: 0,
        card_def: 1,
        target_player: 0,
      },
      { index: 200, kind: 'attack', label: 'Ember', attack_index: 0 },
      { index: 300, kind: 'retreat_to_bench', label: 'Retreat to Pidgey', bench_index: 0 },
      { index: 301, kind: 'retreat_to_bench', label: 'Retreat to Pidgey', bench_index: 1 },
    ],
    ...overrides,
  };
}

describe('ct-arena adapter', () => {
  const catalog = new CtCardCatalog(SAMPLE_CARDS);

  it('maps main phase snapshot, hand options, attacks, and multi-retreat sentinel', () => {
    const adapted = adaptSnapshotToGameView(makeBaseSnapshot(), catalog);
    const { gameView, retreatActions } = adapted;

    expect(gameView.phase).toBe(2);
    expect(gameView.players[0].hand).toHaveLength(2);
    expect(gameView.players[0].hand[0].imageUrl).toBe('/api/v1/card-images/1');
    // Opponent hand is concealed (fog of war)
    expect(gameView.players[1].hand).toHaveLength(5);
    expect(gameView.players[1].hand.every((c) => c.name === 'Unknown')).toBe(true);

    // Main decision options
    expect(gameView.decision?.kind).toBe('main');
    expect(gameView.decision?.options.some((o) => o.type === CabtOptionType.END && o.index === 0)).toBe(true);
    const attachOpt = gameView.decision?.options.find((o) => o.index === 100);
    expect(attachOpt?.hand).toEqual({ playerIndex: 0, handIndex: 0 });
    expect(attachOpt?.boardTarget).toEqual({ ownerIndex: 0, slot: 'active', index: 0 });

    // Attacks and multi-target retreat
    const avail = gameView.players[0].availableActions;
    expect(avail?.active?.attacks[0]).toMatchObject({ name: 'Ember', legal: true, optionIndex: 200 });
    expect(avail?.active?.retreat.legal).toBe(true);
    expect(avail?.active?.retreat.optionIndex).toBe(MULTI_RETREAT_SENTINEL);
    expect(retreatActions).toHaveLength(2);

    const retreatDecision = buildMultiRetreatDecision(gameView, retreatActions, 5.5, 0);
    expect(retreatDecision.kind).toBe('choose-option');
    expect(retreatDecision.options.map((o) => o.board)).toEqual([
      { ownerIndex: 0, slot: 'bench', index: 0 },
      { ownerIndex: 0, slot: 'bench', index: 1 },
    ]);
  });

  it('maps optional setup bench prompt with passActionIndex', () => {
    const snap = makeBaseSnapshot({
      view: {
        ...makeBaseSnapshot().view,
        phase: 'Setup',
        pending_kind: 2,
        pending_is_mine: true,
      },
      legal_actions: [
        { index: 0, kind: 'end_or_done', label: 'Done' },
        { index: 63, kind: 'select_hand', label: 'Bench Pidgey', hand_index: 0, card_def: 11 },
      ],
    });
    const adapted = adaptSnapshotToGameView(snap, catalog);
    expect(adapted.gameView.decision?.kind).toBe('choose-cards');
    expect(adapted.gameView.decision?.min).toBe(0);
    expect(adapted.gameView.decision?.options).toHaveLength(1);
    expect(adapted.passActionIndex).toBe(0);
  });

  it('maps prize selection prompt to choose-prize', () => {
    const snap = makeBaseSnapshot({
      view: {
        ...makeBaseSnapshot().view,
        pending_kind: 25,
        pending_is_mine: true,
        my_face_up_prizes: [null, 10],
      },
      legal_actions: [
        { index: 400, kind: 'select_prize', label: 'Prize 1', prize_index: 0 },
        { index: 401, kind: 'select_prize', label: 'Prize 2', prize_index: 1 },
      ],
    });
    const adapted = adaptSnapshotToGameView(snap, catalog);
    expect(adapted.gameView.decision?.kind).toBe('choose-prize');
    expect(adapted.gameView.decision?.options[0].card).toBeUndefined();
    expect(adapted.gameView.decision?.options[1].card?.name).toBe('Charmander');
  });

  it('renders Done-only non-card prompt as choose-option instead of a fake card', () => {
    const snap = makeBaseSnapshot({
      view: {
        ...makeBaseSnapshot().view,
        phase: 'Setup',
        pending_kind: 2,
        pending_is_mine: true,
      },
      legal_actions: [{ index: 0, kind: 'end_or_done', label: 'Done' }],
    });
    const adapted = adaptSnapshotToGameView(snap, catalog);
    expect(adapted.gameView.decision?.kind).toBe('choose-option');
    expect(adapted.gameView.decision?.options).toHaveLength(1);
    expect(adapted.gameView.decision?.options[0].card).toBeUndefined();
  });

  it('parses ct-engine winner formats including Draw', () => {
    expect(parseWinner(0)).toBe(0);
    expect(parseWinner({ Winner: 1 })).toBe(1);
    expect(parseWinner(2)).toBe(3);
    expect(parseWinner(null)).toBeUndefined();
  });
});
