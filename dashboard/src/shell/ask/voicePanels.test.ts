// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from 'vitest';
import type { SpacesDocument } from '../spaces/model';
import { applyVoiceAction, previewVoiceAction, resolveVoicePanels, spokenSpaces } from './voicePanels';

const space = (id: string, name: string, tabs: string[]) => ({
  id, name, kind: 'panels' as const, layout: 'grid' as const, split: 0.5, wallpaper: 'aurora',
  slots: tabs.map(tab => ({ tabs: [tab], active_tab: 0 })), saved_layouts: [],
});
const doc = {
  version: 1, active_space_id: 'home', updated_at: null,
  spaces: [space('home', 'Home', ['notes', 'map']), space('barn', 'Barn Space', ['map', 'notes', 'files'])],
  display_pins: { 'wall-1': 'home', 'phone-1': 'home', 'desk-2': 'home' },
} as unknown as SpacesDocument;

const act = (text: string, d = doc) => {
  const r = resolveVoicePanels(d, text);
  if (r?.kind !== 'action') throw new Error(JSON.stringify(r));
  return r.action;
};

describe('voice panel resolver', () => {
  it('gives Spaces and panels stable numbers and names', () => {
    const s = spokenSpaces(doc);
    expect(s.map(x => [x.number, x.name])).toEqual([[1, 'Home'], [2, 'Barn Space']]);
    expect(s[1]!.panels.map(p => p.number)).toEqual([1, 2, 3]);
    expect(s[1]!.panels[1]!.name).toBe('Notes');
  });
  it('expands a Space to all its panels on a named display', () => {
    const a = act('bring up all panels for the Barn space on the wall display');
    expect(a.spaceId).toBe('barn');
    expect(a.whole).toBe(true);
    expect(a.panels).toHaveLength(3);
    expect(a.target).toEqual({ kind: 'display', displayId: 'wall-1' });
  });
  it('opens a numbered panel of the active Space on a display', () => {
    const a = act('open panel 2 on my phone');
    expect(a.panels.map(p => [p.spaceId, p.number])).toEqual([['home', 2]]);
    expect(a.target).toEqual({ kind: 'display', displayId: 'phone-1' });
    expect(act('open panel three of Barn').panels[0]!.id).toBe('files');
  });
  it('resolves a panel by name, and defaults to this screen', () => {
    const a = act('show the files panel');
    expect(a.spaceId).toBe('barn');
    expect(a.target).toEqual({ kind: 'here' });
  });
  it('asks when the target, Space, panel or name is unknown or ambiguous', () => {
    const q = (t: string) => { const r = resolveVoicePanels(doc, t); expect(r?.kind).toBe('ask'); return r?.kind === 'ask' ? r.question : ''; };
    expect(q('open panel 1 on the garage display')).toContain('garage');
    expect(q('open panel 1 on the display')).toContain('More than one display');
    expect(q('show all panels for the Shed space')).toContain('shed');
    expect(q('open panel 4')).toContain('no panel 4');
    expect(q('show the map panel')).toContain('more than one Space');
  });
  it('ignores utterances that are not panel commands', () => {
    expect(resolveVoicePanels(doc, 'open files')).toBeUndefined();
    expect(resolveVoicePanels(doc, 'approve the request')).toBeUndefined();
    expect(resolveVoicePanels(doc, 'stop the barn space app')).toBeUndefined();
  });
  it('asks honestly when Spaces are not connected', () => {
    expect(resolveVoicePanels(undefined, 'open panel 1')?.kind).toBe('ask');
  });
});

describe('preview and apply', () => {
  it('previews as a view change and applies by pinning the Space', () => {
    const a = act('bring up all panels for the Barn space on the wall display');
    const text = previewVoiceAction(a);
    expect(text).toContain('all panels of Barn Space');
    expect(text).toContain('wall-1');
    expect(text).toContain('nothing on the box changes');
    const next = applyVoiceAction(doc, a);
    expect(next.display_pins!['wall-1']).toBe('barn');
    expect(doc.display_pins!['wall-1']).toBe('home');
  });
  it('selects the Space when the target is this screen', () => {
    expect(applyVoiceAction(doc, act('show the files panel')).active_space_id).toBe('barn');
  });
});
