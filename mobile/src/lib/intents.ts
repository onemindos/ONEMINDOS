// SPDX-License-Identifier: Apache-2.0
// N2: the links that the Quick Settings tile, the status notification, the Android long-press menu and the
// voice assistants (Google App Actions, Siri later) open. Every one of them only OPENS something:
// "Stop everything" opens the two-second hold sheet, "Needs you" the review list, "Ask OneMind" the Ask tab.
// A link, a tile or a voice command can never stop, approve or resume anything by itself.

export type Intent = 'stop' | 'ask' | 'needs-you';

/** The words an assistant may pass as `feature` (App Actions OPEN_APP_FEATURE), lower-cased. */
const FEATURES: Record<string, Intent> = {
  stop: 'stop',
  'stop everything': 'stop',
  ask: 'ask',
  'ask onemind': 'ask',
  'needs you': 'needs-you',
  'needs-you': 'needs-you',
  approvals: 'needs-you',
};

/**
 * `onemind://stop` and `onemind://assistant?feature=<word>`. Plain `onemind://ask` and `onemind://approvals` are
 * already routes of the navigator, so they are not repeated here. Anything else (or a malformed link) is no intent.
 */
export function parseIntentLink(url: string | null | undefined): Intent | undefined {
  if (!url || !url.startsWith('onemind://')) return undefined;
  const rest = url.slice('onemind://'.length);
  const [path, query = ''] = rest.split('?', 2) as [string, string | undefined];
  if (path.replace(/\/+$/, '') === 'stop') return 'stop';
  if (path.replace(/\/+$/, '') !== 'assistant') return undefined;
  try {
    const feature = new URLSearchParams(decodeURI(query)).get('feature');
    return feature ? FEATURES[feature.trim().toLowerCase().slice(0, 40)] : undefined;
  } catch {
    return undefined;
  }
}

/** Early launchers pinned a Space under `home`. A plain Home link belongs to the navigator. */
export function parseLegacySpaceLink(url: string | null | undefined): string | undefined {
  const query = url?.match(/^onemind:\/\/home\/*\?([^#]*)/)?.[1];
  if (query === undefined) return undefined;
  try {
    const space = new URLSearchParams(decodeURI(query)).get('space');
    return space && /^[a-z0-9][a-z0-9-]{0,63}$/.test(space) ? space : undefined;
  } catch {
    return undefined;
  }
}
