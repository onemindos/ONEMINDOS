// SPDX-License-Identifier: Apache-2.0
// Voice panel control: every panel and Space has a stable spoken name and a number, and an
// utterance (typed dictation for now) resolves to ONE view-change action. Showing panels never
// needs approval; this module only reads the Spaces document and returns a plan. Voice never
// approves or stops anything: nothing here touches approvals or app control.
import { editSpace, panelScreen, selectSpace, type Space, type SpacesDocument } from '../spaces/model';

export const normalize = (value: string) => value.trim().replace(/\s+/g, ' ').toLowerCase();

export type SpokenPanel = { spaceId: string; spaceName: string; index: number; tab: number; id: string; name: string; number: number };
export type SpokenSpace = { id: string; name: string; number: number; panels: SpokenPanel[] };
export type VoiceTarget = { kind: 'here' } | { kind: 'display'; displayId: string };
export type VoiceAction = { type: 'show-panels'; panels: SpokenPanel[]; spaceId: string; whole: boolean; target: VoiceTarget };
export type VoiceResolution =
  | { kind: 'action'; action: VoiceAction }
  | { kind: 'ask'; question: string };

const NUMBERS: Record<string, number> = { one: 1, two: 2, three: 3, four: 4, first: 1, second: 2, third: 3, fourth: 4 };
const editable = (space: Space) => space.kind === 'panels' && space.id !== 'overview';

/** Spaces numbered in document order (Space 1 is the first); panels numbered by slot (Panel 1 to 4) inside their Space. */
export function spokenSpaces(doc: SpacesDocument | undefined): SpokenSpace[] {
  return (doc?.spaces ?? []).flatMap((space, i) => editable(space) ? [{
    id: space.id, name: space.name, number: i + 1,
    panels: space.slots.flatMap((slot, index) => {
      const id = slot.tabs[slot.active_tab];
      return id ? [{ spaceId: space.id, spaceName: space.name, index, tab: slot.active_tab, id, number: index + 1,
        name: panelScreen(id)?.title ?? (id === 'notes' ? 'Notes' : id) }] : [];
    }),
  }] : []);
}

const tokens = (value: string) => normalize(value).split(/[^a-z0-9]+/).filter(Boolean);
const FILLER = new Set(['the', 'my', 'a', 'display', 'screen', 'monitor', 'on', 'to']);

function resolveTarget(doc: SpacesDocument, phrase: string): VoiceTarget | string {
  const want = tokens(phrase);
  if (!want.length || /^(?:this|here|current)\b/.test(normalize(phrase)) || normalize(phrase) === 'my screen') return { kind: 'here' };
  const pins = Object.keys(doc.display_pins ?? {});
  const known = pins.length ? `Known displays: ${pins.join(', ')}.` : 'No displays are pinned yet.';
  const key = want.filter(word => !FILLER.has(word));
  const hits = pins.filter(id => {
    const own = tokens(id);
    return key.length ? key.every(word => own.includes(word)) : own.length > 0;
  });
  const exact = pins.filter(id => normalize(id) === normalize(phrase));
  const pick = exact.length === 1 ? exact : hits;
  if (pick.length === 1) return { kind: 'display', displayId: pick[0]! };
  return pick.length ? `More than one display matches "${phrase}". Which one? ${pick.join(', ')}` : `I don't know a display called "${phrase}". ${known}`;
}

const VERB = /^(?:bring up|open|show|put up|put|display|send)\s+/;
const stripSpace = (text: string) => text.replace(/^(?:the\s+)?/, '').replace(/\s+space$/, '');

function findSpace(spaces: SpokenSpace[], phrase: string): SpokenSpace | string {
  const name = stripSpace(normalize(phrase));
  const num = /^space (\d+)$/.exec(name);
  const hits = num ? spaces.filter(item => item.number === Number(num[1]))
    : spaces.filter(item => normalize(item.name) === name || stripSpace(normalize(item.name)) === name);
  if (hits.length === 1) return hits[0]!;
  return hits.length ? `More than one Space is called "${phrase}". Say its number.` : `I don't know a Space called "${phrase}". Spaces: ${spaces.map(s => `${s.number} ${s.name}`).join(', ') || 'none'}.`;
}

/**
 * Turns an utterance into one action, or a question to ask back, or undefined when it is not a
 * panel command (the caller then treats it as an ordinary Ask).
 */
export function resolveVoicePanels(doc: SpacesDocument | undefined, utterance: string, activeSpaceId = doc?.active_space_id): VoiceResolution | undefined {
  const text = normalize(utterance.replace(/[.,!?]+$/g, ''));
  if (!VERB.test(text)) return undefined;
  const body = text.replace(VERB, '');
  const split = /^(.*?)\s+on\s+(.+)$/.exec(body);
  const subject = (split ? split[1]! : body).trim();
  const targetPhrase = split ? split[2]! : '';
  const all = /^(?:all|every)(?: of)?(?: the)? panels?(?: (?:for|of|in|on|from))?(?: the)? (.+)$/.exec(subject);
  const one = /^(?:the )?panel (\d+|one|two|three|four)(?:(?: (?:for|of|in|on|from))(?: the)? (.+))?$/.exec(subject);
  const named = /^(?:the )?(.+?) panel(?: (?:for|of|in|on|from)(?: the)? (.+))?$/.exec(subject);
  const wholeSpace = /^(?:the )?(.+) space$/.exec(subject);
  if (!all && !one && !named && !wholeSpace) return undefined;
  if (!doc) return { kind: 'ask', question: 'Spaces are not connected yet.' };
  const spaces = spokenSpaces(doc);
  if (!spaces.length) return { kind: 'ask', question: 'There are no panel Spaces yet.' };

  const target = resolveTarget(doc, targetPhrase);
  if (typeof target === 'string') return { kind: 'ask', question: target };
  const active = spaces.find(item => item.id === activeSpaceId);
  const scope = (phrase?: string) => phrase ? findSpace(spaces, phrase) : active ?? 'Which Space? Open one first or name it.';

  let space: SpokenSpace | string;
  let panels: SpokenPanel[];
  let whole = false;
  if (all || (wholeSpace && !one)) {
    space = findSpace(spaces, (all ? all[1] : wholeSpace![1])!);
    if (typeof space === 'string') return { kind: 'ask', question: space };
    panels = space.panels; whole = true;
  } else if (one) {
    space = scope(one[2]);
    if (typeof space === 'string') return { kind: 'ask', question: space };
    const n = NUMBERS[one[1]!] ?? Number(one[1]);
    panels = space.panels.filter(item => item.number === n);
    if (!panels.length) return { kind: 'ask', question: `${space.name} has no panel ${n}. It has ${space.panels.length}.` };
  } else {
    const label = named![1]!.trim();
    const inScope = named![2] ? scope(named![2]) : undefined;
    if (typeof inScope === 'string') return { kind: 'ask', question: inScope };
    const pool = (inScope ? [inScope] : spaces).flatMap(item => item.panels);
    panels = pool.filter(item => normalize(item.name) === label || item.id === label);
    const owners = new Set(panels.map(item => item.spaceId));
    if (!panels.length) return { kind: 'ask', question: `I don't know a panel called "${label}".` };
    if (owners.size > 1) return { kind: 'ask', question: `"${label}" is in more than one Space (${panels.map(item => item.spaceName).join(', ')}). Which Space?` };
    space = spaces.find(item => item.id === panels[0]!.spaceId)!;
  }
  if (!panels.length) return { kind: 'ask', question: `${space.name} has no panels to show.` };
  return { kind: 'action', action: { type: 'show-panels', panels, spaceId: space.id, whole, target } };
}

/** Plain-language preview shown before anything changes on screen. */
export function previewVoiceAction(action: VoiceAction): string {
  const first = action.panels[0]!;
  const list = action.panels.map(item => `${item.number} ${item.name}`).join(', ');
  const where = action.target.kind === 'here' ? 'on this screen' : `on display ${action.target.displayId}`;
  const what = action.whole ? `all panels of ${first.spaceName} (${list})` : `panel ${list} of ${first.spaceName}`;
  return `Show ${what} ${where}. This only changes what is displayed; nothing on the box changes.`;
}

/** Applies a previewed action to the Spaces document (a view change, no approval needed). */
export function applyVoiceAction(doc: SpacesDocument, action: VoiceAction): SpacesDocument {
  const space = doc.spaces.find(item => item.id === action.spaceId);
  if (!space) return doc;
  // Bring the named panels to the front of their slots, then show the Space.
  const slots = space.slots.map((slot, i) => {
    const hit = action.panels.find(item => item.index === i && slot.tabs[item.tab] === item.id);
    return hit && !action.whole ? { ...slot, active_tab: hit.tab } : slot;
  });
  const edited = editSpace(doc, { ...space, slots });
  if (action.target.kind === 'here') return selectSpace(edited, space.id);
  return { ...edited, display_pins: { ...(edited.display_pins ?? {}), [action.target.displayId]: space.id } };
}
