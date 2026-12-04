/**
 * TypeScript definitions for the ct-ui/1 wire protocol served by ct-arena.
 */

export type CtAttackData = {
  card_id?: number;
  attack_idx?: number;
  name: string;
  cost: number[];
  damage: number;
  extra?: string;
};

export type CtCardData = {
  id: number;
  name_id?: number;
  name: string;
  /** 0 = Pokemon, 1 = Trainer, 2 = Energy */
  kind: number;
  /** 0 = Item, 1 = Supporter, 2 = Stadium, 3 = Tool */
  trainer_kind: number | null;
  /** 0 = Basic, 1 = Stage 1, 2 = Stage 2 */
  stage: number;
  evolves_from: number | null;
  /** 0..9: Grass, Fire, Water, Lightning, Psychic, Fighting, Darkness, Metal, Dragon, Colorless */
  energy_type: number;
  hp: number;
  weakness: number | null;
  resistance: number | null;
  retreat_cost: number;
  prize_value: number;
  flags?: number;
  attacks?: CtAttackData[];
  ability_name?: string | null;
  image?: string;
  image_source?: string;
};

export type CtSlot = {
  occupied: boolean;
  top_card_def: number;
  pokemon_stack_defs: number[];
  energy_defs: number[];
  tool_defs: number[];
  damage: number;
  max_hp: number;
  conditions: number;
  played_turn?: number;
  ability_used_this_turn?: boolean;
  retreat_cost: number;
};

export type CtView = {
  viewer: number;
  turn: number;
  phase: string;
  active_player: number;
  first_player?: number;
  acting_player: number;
  winner: number | { Winner?: number; winner?: number } | null;
  pending_kind: number;
  pending_is_mine: boolean;
  stadium_def: number | null;
  stadium_owner?: number | null;

  my_hand: number[];
  my_deck_count: number;
  my_discard: number[];
  my_lost_zone?: number[];
  my_prizes_left: number;
  my_face_up_prizes?: Array<number | null>;
  my_active: CtSlot | null;
  my_bench: CtSlot[];
  my_bench_limit?: number;
  my_energy_attached_this_turn?: boolean;
  my_supporter_played_this_turn?: boolean;
  my_retreated_this_turn?: boolean;
  my_stadium_played_this_turn?: boolean;

  opp_hand_count: number;
  opp_deck_count: number;
  opp_discard: number[];
  opp_lost_zone?: number[];
  opp_prizes_left: number;
  opp_face_up_prizes?: Array<number | null>;
  opp_active: CtSlot | null;
  opp_bench: CtSlot[];
  opp_bench_limit?: number;
};

export type CtAction = {
  index: number;
  kind: string;
  label?: string;
  source?: number | string | null;
  target?: number | string | null;
  disabled?: boolean;
  card_def?: number | null;
  target_def?: number | null;
  hand_index?: number | null;
  slot_index?: number | null;
  bench_index?: number | null;
  attack_index?: number | null;
  target_player?: number | null;
  prize_index?: number | null;
  energy_index?: number | null;
};

export type CtPending = {
  kind?: string;
  player?: number;
  automatic?: boolean;
  remaining?: number;
  min?: number;
  max?: number;
};

export type CtSeatDescriptor = {
  index?: number;
  seat?: number;
  kind: 'human' | 'agent';
  agent_id?: string | null;
  name?: string;
};

export type CtLogEntry = {
  type?: string;
  seq?: number;
  turn?: number;
  seat?: number;
  kind?: string;
  event?: string;
  label?: string;
  text?: string;
  card?: string | null;
  card_def?: number | null;
  visibility?: string;
  inferred?: boolean;
};

export type CtSnapshot = {
  protocol: string;
  server_version?: string;
  match_id: string;
  seat: number;
  seq: number;
  mode: string;
  is_over: boolean;
  result?: { winner?: number | { Winner?: number; winner?: number } | null } | null;
  action_space?: number;
  pending?: CtPending | null;
  view: CtView;
  actions?: CtAction[];
  legal_actions: CtAction[];
  prompt?: {
    pending_kind: number;
    pending_is_mine: boolean;
    prompt_type: string;
  };
  seats: CtSeatDescriptor[];
  log?: CtLogEntry[];
};

export type CtDeckIndexEntry = {
  size: number;
  archetype?: string;
};
