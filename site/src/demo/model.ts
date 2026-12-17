// SPDX-License-Identifier: Apache-2.0
// The entire exercise lives in one tab. The sample clock advances only on a decision or request.
export const screens = {
  overview: 'Overview', legacy: 'Legacy', apps: 'Apps', approvals: 'Approvals',
  market: 'Market', activity: 'Activity', greenhouse: 'Greenhouse', ntfy: 'ntfy',
} as const;
export type Screen = keyof typeof screens;

export const requests = {
  note: {
    title: 'Save a greenhouse note',
    byline: 'Legacy · Greenhouse',
    prompt: 'Save this note to Bay 2?',
    detail: '“Humidity rose from 82% to 91% after the 5 AM watering. Check the vents before the next watering.”',
    scope: 'This adds one sample note. No vents or other devices will move.',
    approved: 'Greenhouse note saved', declined: 'Greenhouse note declined',
    pending: 'Legacy requested a note',
  },
  ntfy: {
    title: 'Install ntfy',
    byline: 'You · Market',
    prompt: 'Add ntfy to Home?',
    detail: 'You’ll see a sample alert about the greenhouse in Apps.',
    scope: 'This only adds a demo tile. Nothing is installed and no notification is sent.',
    approved: 'ntfy added to Apps', declined: 'ntfy request declined', pending: 'ntfy requested',
  },
} as const;
export type Item = keyof typeof requests;
export type Status = 'available' | 'pending' | 'approved' | 'declined';
export type Entry = {
  minute: number;
  icon: 'note' | 'drop' | 'bell' | 'check' | 'close' | 'leaf';
  text: string;
  screen: Screen;
};

export function sample() {
  const status: Record<Item, Status> = { note: 'pending', ntfy: 'available' };
  const history: Entry[] = [
    { minute: 361, icon: 'note', text: requests.note.pending, screen: 'approvals' },
    { minute: 360, icon: 'drop', text: 'Humidity reached 91%', screen: 'greenhouse' },
    { minute: 300, icon: 'leaf', text: 'Bay 2 watered', screen: 'greenhouse' },
  ];
  return { status, history };
}

export function change(session: ReturnType<typeof sample>, item: Item, next: Exclude<Status, 'available'>) {
  const current = session.status[item];
  if (next === 'pending' ? current !== 'available' && current !== 'declined' : current !== 'pending') return;
  session.status[item] = next;
  const entry: Entry = {
    minute: session.history[0].minute + 1,
    icon: next === 'approved' ? 'check' : next === 'declined' ? 'close' : item === 'ntfy' ? 'bell' : 'note',
    text: requests[item][next],
    screen: next === 'approved' ? item === 'note' ? 'greenhouse' : 'ntfy' : 'approvals',
  };
  session.history.unshift(entry);
  return entry;
}
