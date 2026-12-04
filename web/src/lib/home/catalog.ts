import { ctArenaClient } from '../ct-arena/client';

export type AgentOption = {
  id: string;
  name: string;
  description?: string;
  path?: string;
};

export type DeckOption = {
  id: string;
  name: string;
  deckUrl: string;
};

export type GameLogEntry = {
  id: string;
  name: string;
  file: string;
  createdAt?: string;
  players?: string[];
  description?: string;
};

const FALLBACK_AGENTS: AgentOption[] = [
  {
    id: 'heuristic',
    name: 'heuristic',
    description: 'Built-in ct-arena heuristic agent.',
  },
  {
    id: 'random',
    name: 'random',
    description: 'Built-in ct-arena uniform random agent.',
  },
];

export async function loadAgentOptions(): Promise<AgentOption[]> {
  try {
    const agents = await ctArenaClient.fetchAgents();
    if (agents.length) {
      return agents.map((a) => ({
        id: a.id,
        name: a.name,
      }));
    }
  } catch {
    // Fall back when server is unreachable during static preview.
  }
  return FALLBACK_AGENTS;
}

export type QuickPlayConfig = {
  agent: AgentOption;
  playerDeck: DeckOption;
  botDeck: DeckOption;
  public?: boolean;
};

export async function loadQuickPlayConfig(): Promise<QuickPlayConfig> {
  const [agents, decks] = await Promise.all([loadAgentOptions(), loadDeckOptions()]);
  const agent = agents[0] ?? FALLBACK_AGENTS[0];
  const pick = (fallback: string): DeckOption =>
    decks.length
      ? decks[Math.floor(Math.random() * decks.length)]
      : { id: fallback, name: fallback, deckUrl: '' };
  return {
    agent,
    playerDeck: pick('Charizard/Pidgeot'),
    botDeck: pick('Dragapult'),
  };
}

export async function loadGameLogs(): Promise<GameLogEntry[]> {
  return loadJsonList<GameLogEntry>('/game-logs/logs.json', 'logs').catch(() => []);
}

export async function loadDeckOptions(): Promise<DeckOption[]> {
  try {
    const decks = await ctArenaClient.fetchDecks();
    return decks.map((deck) => ({
      id: deck.id,
      name: deck.name,
      deckUrl: '',
    }));
  } catch {
    return [];
  }
}

async function loadJsonList<T extends { id?: unknown }>(url: string, key: string): Promise<T[]> {
  const response = await fetch(url);
  if (!response.ok) {
    if (response.status === 404) {
      return [];
    }
    throw new Error(`${url}: ${response.status}`);
  }

  const json = await response.json();
  const list = Array.isArray(json) ? json : json?.[key];
  if (!Array.isArray(list)) {
    throw new Error(`${url}: expected an array or { "${key}": [...] }`);
  }
  return list.filter((item): item is T => !!item && typeof item === 'object' && typeof item.id === 'string');
}
