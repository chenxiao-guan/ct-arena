import { ctArenaClient, type CtStartOptions, type PlayerControl, type SaveReplayResponse } from '../ct-arena/client';

export type { PlayerControl, SaveReplayResponse };

export const localGameApi = {
  start(
    player1Deck: string | number[],
    player2Deck: string | number[],
    options: CtStartOptions = {},
  ) {
    return ctArenaClient.start(player1Deck, player2Deck, options);
  },

  // The one gameplay command: answer the current decision with option indexes.
  select(seq: number, indexes: number[]) {
    return ctArenaClient.select(seq, indexes);
  },

  viewSeat(seat: number) {
    return ctArenaClient.viewSeat(seat);
  },

  stepAi() {
    return ctArenaClient.stepAi();
  },

  reset() {
    ctArenaClient.reset();
  },

  async saveReplay(): Promise<SaveReplayResponse> {
    return { ok: false, error: 'Replay saving is not yet enabled in ct-arena.' };
  },
};
