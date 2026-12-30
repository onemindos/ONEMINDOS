// SPDX-License-Identifier: Apache-2.0
import { OneMindError, type HomeBody, type OneMind } from '@onemind/sdk';

export type HomeCard = NonNullable<HomeBody['widgets']>[number] & { content?: { title: string; value?: string } };
export const HOME_LIMIT = 12;
export const PAGE_CARD_LIMIT = 24;

export function homeCards(home: Pick<HomeBody, 'widgets'>, starter: HomeCard[]): HomeCard[] {
  return home.widgets?.length ? home.widgets : starter;
}

export function moveCard<T>(cards: T[], from: number, to: number): T[] {
  if (from < 0 || from === to || to < 0 || to >= cards.length) return cards;
  const next = cards.slice();
  const [card] = next.splice(from, 1);
  next.splice(to, 0, card!);
  return next;
}

const widgetSignature = (cards: HomeCard[] | undefined) => JSON.stringify((cards ?? []).map(({ id, size }) => [id, size ?? 'regular']));

/** Preserve concurrent appearance, dock and recent changes. A simultaneous card edit needs review. */
export async function saveHomeCards(api: OneMind['me']['home'], baseline: HomeCard[], cards: HomeCard[]) {
  for (let attempt = 0; ; attempt++) {
    const { home, etag } = await api.get();
    if (widgetSignature(home.widgets) !== widgetSignature(baseline)) {
      throw new Error('Someone changed these cards. Reopen Edit to see the latest layout.');
    }
    try {
      return await api.save({ ...home, widgets: cards.map(({ id, size }) => ({ id, size })) }, etag);
    } catch (error) {
      if (!(error instanceof OneMindError && error.status === 412 && attempt < 2)) throw error;
    }
  }
}
