// SPDX-License-Identifier: Apache-2.0
// P2: the sheet's Ask box ranking. One list of things the person can open, ranked by how well the text matches:
// a name that starts with it, then a word that starts with it, then a name that contains it. Pure, so it is tested
// without a screen. Nothing here runs anything: a result only opens a place on the phone.

export interface Openable {
  key: string;
  title: string;
  /** Where it comes from, shown small: "Built-in app", "App", "Search". */
  kind: string;
  subtitle?: string;
}

const norm = (s: string) => s.trim().toLowerCase();

/** 0 = no match; higher is better. */
export function score(query: string, title: string): number {
  const q = norm(query);
  const t = norm(title);
  if (!q) return 0;
  if (t === q) return 4;
  if (t.startsWith(q)) return 3;
  if (t.split(/[\s\-_/]+/).some((w) => w.startsWith(q))) return 2;
  return t.includes(q) ? 1 : 0;
}

export function rankOpenables<T extends Openable>(query: string, items: T[], limit = 6): T[] {
  const seen = new Set<string>();
  return items
    .map((i) => ({ i, s: score(query, i.title) }))
    .filter((x) => x.s > 0)
    .sort((a, b) => b.s - a.s || a.i.title.localeCompare(b.i.title))
    .filter((x) => (seen.has(x.i.key) ? false : (seen.add(x.i.key), true)))
    .slice(0, limit)
    .map((x) => x.i);
}

/** The box search's deep link (`onemind://app/<id>/<route>`) as the app id this phone can open, if any. */
export function appOfLink(link: string): string | undefined {
  const m = /^onemind:\/\/app\/([a-z0-9-]+)/.exec(link);
  return m?.[1];
}

/** A sentence that is not a match for anything becomes "Ask Legacy: ..." at the top. */
export function askFirst(query: string, ranked: Openable[]): boolean {
  const q = query.trim();
  return q.length > 0 && !ranked.some((i) => score(q, i.title) >= 3);
}
