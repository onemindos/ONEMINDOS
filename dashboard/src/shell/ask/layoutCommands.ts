// SPDX-License-Identifier: Apache-2.0
import { addPanel, editSpace, LAYOUTS, layoutSpace, panelScreen, selectSpace, type Layout, type SpacesDocument } from '../spaces/model';

export const normalize = (value: string) => value.trim().replace(/\s+/g, ' ').toLowerCase();
export type LayoutCommand = { type: 'add-notes' } | { type: 'move-panel'; index: number; display: string }
  | { type: 'set-layout'; layout: Layout };

export function layoutCommand(text: string): LayoutCommand | undefined {
  if (/^add notes$/i.test(text.trim())) return { type: 'add-notes' };
  const layoutName = /^layout (.+)$/.exec(normalize(text))?.[1]?.replace(/\s*\+\s*|\s+/g, '-');
  if (layoutName) {
    const layout = layoutName === 'main' ? 'main-two' : layoutName;
    if (Object.hasOwn(LAYOUTS, layout)) return { type: 'set-layout', layout: layout as Layout };
  }
  const move = /^move panel ([1-4]) to display ([A-Za-z0-9][\w.:-]{0,79})$/i.exec(text.trim());
  return move ? { type: 'move-panel', index: Number(move[1]) - 1, display: move[2]! } : undefined;
}

export function runLayoutCommand(doc: SpacesDocument | undefined, command: LayoutCommand): SpacesDocument | string {
  const source = doc?.spaces.find(space => space.id === doc.active_space_id);
  if (!doc || !source) return 'Spaces are not connected yet.';
  if (source.kind !== 'panels' || source.id === 'overview') return 'Open an editable panel Space first.';
  if (command.type === 'set-layout') {
    if (source.layout === command.layout) return doc;
    const next = layoutSpace(source, command.layout);
    return next ? editSpace(doc, next) : 'Close a few tabs before reducing the number of panels.';
  }
  if (command.type === 'add-notes') {
    const next = addPanel(source, 'notes');
    return next ? editSpace(doc, next) : 'Close a tab before adding Notes.';
  }
  const slot = source.slots[command.index];
  if (!slot) return `Panel ${command.index + 1} is not in this Space.`;
  const aliases = /^\d+$/.test(command.display) ? [command.display, `display-${command.display}`, `display${command.display}`] : [command.display];
  const pins = Object.entries(doc.display_pins ?? {});
  const match = aliases.flatMap(alias => pins.filter(([id]) => normalize(id) === normalize(alias)));
  if (match.length > 1) return 'More than one display matches. Enter its full display ID.';
  const target = doc.spaces.find(space => space.id === match[0]?.[1]);
  if (!target) return `No Space is pinned to display ${command.display}.`;
  if (target.id === source.id) return 'This Space is already on that display.';
  if (target.id === 'overview' || target.kind !== 'panels') return 'Pin an editable panel Space to that display first.';
  if (target.slots.length >= 4) return `${target.name} already has four panels.`;
  const next = addPanel(target, slot.tabs[0]!);
  if (!next) return 'The target Space has no room for that panel.';
  const from = { ...source, slots: source.slots.filter((_, index) => index !== command.index) };
  const to = { ...next, slots: [...target.slots, slot] };
  return editSpace(editSpace(doc, from), to);
}

export function findPanels(doc: SpacesDocument | undefined, query: string) {
  if (!query) return [];
  const spaces = doc?.spaces.filter(space => space.kind === 'panels' && space.id !== 'overview') ?? [];
  return spaces.flatMap(space => space.slots.flatMap((slot, index) => slot.tabs.flatMap((id, tab) => {
    const label = panelScreen(id)?.title ?? (id === 'notes' ? 'Notes' : id);
    return [label, id, id === 'map' ? 'OneMap' : ''].some(name => normalize(name).includes(query))
      ? [{ space, index, tab, id, label }] : [];
  })));
}

export function openPanel(doc: SpacesDocument, spaceId: string, index: number, tab: number, id: string): SpacesDocument {
  const space = doc.spaces.find(item => item.id === spaceId);
  const slot = space?.slots[index];
  if (!space || !slot || slot.tabs[tab] !== id) return doc;
  const selected = selectSpace(doc, space.id);
  if (slot.active_tab === tab) return selected;
  return editSpace(selected, { ...space, slots: space.slots.map((item, i) => i === index ? { ...item, active_tab: tab } : item) });
}
