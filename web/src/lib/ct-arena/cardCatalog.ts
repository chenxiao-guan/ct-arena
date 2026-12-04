import type { AttackView, CardView, PowerView } from '../game/types';
import type { CtCardData } from './types';

/**
 * ct-engine energy_type integer -> cabt-viewer normalized energy name.
 * Matches hotseat.html ENERGY table:
 * 0: grass, 1: fire, 2: water, 3: lightning, 4: psychic,
 * 5: fighting, 6: darkness, 7: metal, 8: dragon, 9: colorless.
 */
export const CT_ENERGY_NAMES: Record<number, string> = {
  0: 'grass',
  1: 'fire',
  2: 'water',
  3: 'lightning',
  4: 'psychic',
  5: 'fighting',
  6: 'darkness',
  7: 'metal',
  8: 'dragon',
  9: 'colorless',
};

const TRAINER_TYPE_NAMES: Record<number, string> = {
  0: 'Item',
  1: 'Supporter',
  2: 'Stadium',
  3: 'Tool',
};

const STAGE_NAMES: Record<number, string> = {
  0: 'Basic',
  1: 'Stage 1',
  2: 'Stage 2',
};

export function ctEnergyName(code: number | null | undefined): string {
  if (code == null) return 'colorless';
  return CT_ENERGY_NAMES[code] ?? 'colorless';
}

export class CtCardCatalog {
  private byId = new Map<number, CtCardData>();
  private loaded = false;
  private loadingPromise: Promise<void> | null = null;

  constructor(cards?: CtCardData[]) {
    if (cards) {
      this.setCards(cards);
    }
  }

  get isLoaded(): boolean {
    return this.loaded;
  }

  setCards(cards: CtCardData[]) {
    this.byId.clear();
    for (const card of cards) {
      this.byId.set(Number(card.id), card);
    }
    this.loaded = true;
  }

  async ensureLoaded(): Promise<void> {
    if (this.loaded) return;
    if (!this.loadingPromise) {
      this.loadingPromise = fetch('/api/v1/cards')
        .then(async (res) => {
          if (!res.ok) {
            throw new Error(`/api/v1/cards: ${res.status}`);
          }
          const json = await res.json();
          const cards = Array.isArray(json?.cards) ? (json.cards as CtCardData[]) : [];
          this.setCards(cards);
        })
        .catch((err) => {
          this.loadingPromise = null;
          throw err;
        });
    }
    return this.loadingPromise;
  }

  get(cardDef: number | null | undefined): CtCardData | undefined {
    if (cardDef == null) return undefined;
    return this.byId.get(Number(cardDef));
  }

  toCardView(
    cardDef: number | null | undefined,
    opts: { serial?: number; playerIndex?: number } = {},
  ): CardView {
    if (cardDef == null) {
      return {
        name: 'Unknown',
        fullName: 'Unknown',
        serial: opts.serial,
        playerIndex: opts.playerIndex,
      };
    }
    const raw = this.byId.get(Number(cardDef));
    if (!raw) {
      const fallback = `Card #${cardDef}`;
      return {
        id: Number(cardDef),
        name: fallback,
        fullName: fallback,
        serial: opts.serial,
        playerIndex: opts.playerIndex,
      };
    }

    const superType =
      raw.kind === 0 ? 'Pokemon' : raw.kind === 1 ? 'Trainer' : 'Energy';
    const energyName = ctEnergyName(raw.energy_type);
    const attacks: AttackView[] = (raw.attacks ?? []).map((atk) => ({
      name: atk.name,
      cost: (atk.cost ?? []).map((c) => ctEnergyName(c)),
      damage: atk.damage ? String(atk.damage) : '',
      text: atk.extra && atk.extra !== 'None' ? atk.extra : undefined,
    }));
    const powers: PowerView[] = raw.ability_name
      ? [{ name: raw.ability_name, powerType: 'Ability' }]
      : [];

    const retreat = Array.from({ length: Math.max(0, raw.retreat_cost ?? 0) }, () => 'colorless');
    const isBasicEnergy = raw.kind === 2 && /\bBasic\b/i.test(raw.name);

    return {
      id: raw.id,
      serial: opts.serial,
      playerIndex: opts.playerIndex,
      name: raw.name,
      fullName: raw.name,
      imageUrl: raw.image || undefined,
      superType,
      cardType: raw.kind === 0 ? energyName : undefined,
      trainerType: raw.kind === 1 && raw.trainer_kind != null
        ? TRAINER_TYPE_NAMES[raw.trainer_kind] ?? 'Trainer'
        : undefined,
      energyType: raw.kind === 2 ? (isBasicEnergy ? energyName : 'special') : undefined,
      stage: raw.kind === 0 ? (STAGE_NAMES[raw.stage] ?? 'Basic') : undefined,
      hp: raw.kind === 0 ? raw.hp : undefined,
      retreat,
      attacks: attacks.length ? attacks : undefined,
      powers: powers.length ? powers : undefined,
    };
  }
}

export const ctCardCatalog = new CtCardCatalog();
