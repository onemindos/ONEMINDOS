// SPDX-License-Identifier: Apache-2.0
import type { BuiltinApp } from '../api/client';
import type { StatusView } from '../api/types';
import { groupOf, inGroup, launcherApps, opensOnPhone, searchApps, tagsFor } from './launcherModel';

const app = (id: string, over: Partial<BuiltinApp> = {}): BuiltinApp => ({
  id, name: id[0]!.toUpperCase() + id.slice(1), description: null, icon: 'Folder', color: '#296CA2', route: `/apps/${id}`, panels: [], cli_group: id,
  state: 'existing', kinds: [], roles: ['owner'], mcp_tools: [], nats_subjects: [], ...over,
} as BuiltinApp);
const status = (over: Record<string, { state: string; summary: string }>) => ({ state: 'attention', ...over }) as unknown as StatusView;

it('files known apps and sends an unknown id to More instead of hiding it', () => {
  expect(groupOf(app('notes'))).toBe('daily');
  expect(groupOf(app('cameras'))).toBe('home');
  expect(groupOf(app('backups'))).toBe('box');
  expect(groupOf(app('something-new'))).toBe('more');
});

it('keeps Market out of the launcher grid', () => {
  expect(launcherApps([app('notes'), app('market')]).map(a => a.id)).toEqual(['notes']);
});

it('searches name, id and description, every word must match', () => {
  const list = [app('notes', { description: 'Write things down' }), app('calendar'), app('contacts', { name: 'People' })];
  expect(searchApps(list, 'NOTE').map(a => a.id)).toEqual(['notes']);
  expect(searchApps(list, 'down write').map(a => a.id)).toEqual(['notes']);
  expect(searchApps(list, 'people').map(a => a.id)).toEqual(['contacts']);
  expect(searchApps(list, 'zzz')).toEqual([]);
  expect(searchApps(list, '  ')).toHaveLength(3);
  expect(inGroup(list, 'daily').map(a => a.id)).toEqual(['notes', 'calendar', 'contacts']);
});

describe('status tags', () => {
  it('flags an unavailable app and nothing else about it', () => {
    expect(tagsFor(app('terminal', { state: 'unavailable' }), undefined, 0).map(t => t.short)).toEqual(['Unavailable']);
  });
  it('counts waiting approvals only when there are some', () => {
    expect(tagsFor(app('approvals'), undefined, 3)[0]).toMatchObject({ short: '3', tone: 'warn' });
    expect(tagsFor(app('approvals'), undefined, 0)).toEqual([]);
  });
  it('says Update, Set up or Look from what the box reports', () => {
    expect(tagsFor(app('updates'), status({ updates: { state: 'attention', summary: '1 update' } }), 0)[0]!.short).toBe('Update');
    expect(tagsFor(app('backups'), status({ backups: { state: 'attention', summary: 'backups are not set up' } }), 0)[0]!.short).toBe('Set up');
    expect(tagsFor(app('backups'), status({ backups: { state: 'attention', summary: 'backups are out of date' } }), 0)[0]).toMatchObject({ short: 'Look', tone: 'warn' });
    expect(tagsFor(app('network'), status({ mesh: { state: 'critical', summary: 'mesh down' } }), 0)[0]).toMatchObject({ short: 'Look', tone: 'bad' });
    expect(tagsFor(app('backups'), status({ backups: { state: 'ok', summary: 'ok' } }), 0)).toEqual([]);
  });
  it('does not guess when the status is unread: an unknown source gets no tag', () => {
    expect(tagsFor(app('backups'), undefined, 0)).toEqual([]);
    expect(tagsFor(app('backups'), status({ backups: { state: 'unknown', summary: 'could not be read' } }), 0)).toEqual([]);
  });
  it('tells you when an app only opens on the dashboard', () => {
    expect(opensOnPhone(app('notes', { state: 'records' }))).toBe(true);
    expect(opensOnPhone(app('weather'))).toBe(true);
    expect(opensOnPhone(app('studio'))).toBe(false);
    expect(tagsFor(app('studio'), undefined, 0)[0]).toMatchObject({ short: 'Dashboard' });
  });
});
