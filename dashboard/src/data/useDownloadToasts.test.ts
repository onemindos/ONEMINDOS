// SPDX-License-Identifier: Apache-2.0
// #693, WO-98: a download that reached Files shows one message with "Open" and "Show"; old lines, read lines, other
// notifications and another person's held download do not. More than three files within ten seconds make one message.
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, vi } from 'vitest';
import type { NotificationItem } from '../api/wiring';
import type { DownloadPlace } from '../files/api';
import { useDownloadToasts, type DownloadToast } from './useDownloadToasts';

const id = (n: number) => `dl_${String(n).padStart(24, '0')}`;
const note = (n: number, over: Partial<NotificationItem> = {}): NotificationItem => ({
  id: `ntf_${n}`, severity: 'info', topic: 'storage', title: 'words that are never read', body: '', link: `/files/downloads/${id(n)}`,
  source: 'gateway', action_id: null, alert_id: null, created_at: '2026-12-25T12:00:00Z', read_at: null, ...over,
});
const place = (n: number, over: Partial<DownloadPlace> = {}): DownloadPlace => ({
  id: id(n), name: `f${n}.pdf`, display_name: `f${n}.pdf`, message: `f${n}.pdf is in your Files, under Downloads.`, size: 1, sha256: 'x', verdict: 'clean', reason: '',
  received_at: '2026-12-25T12:00:00Z', state: 'in_files', person_id: null, root: 'home:me', path: `/Downloads/f${n}.pdf`, ...over,
});

function setup(places: Record<string, DownloadPlace | Error> = {}) {
  const open = new Map<number, DownloadToast>();
  let next = 1;
  const show = vi.fn((t: DownloadToast) => { open.set(next, t); return next++; });
  const go = vi.fn();
  const ask = vi.fn(async (x: string) => {
    const p = places[x] ?? place(Number(x.slice(3)));
    if (p instanceof Error) throw p;
    return p;
  });
  const deps = { me: 'me', place: ask, show, dismiss: (n: number) => void open.delete(n), go };
  const hook = renderHook(({ items }) => useDownloadToasts(items, deps), { initialProps: { items: [note(0)] as NotificationItem[] | undefined } });
  const all = [note(0)];
  const arrive = async (...notes: NotificationItem[]) => {
    all.unshift(...notes);
    hook.rerender({ items: [...all] });
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
  };
  return { open, show, go, ask, arrive, titles: () => [...open.values()].map((t) => t.title) };
}

beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { vi.useRealTimers(); });

describe('Download messages (#693, WO-98)', () => {
  it('removes an open toast and ignores a late download reply when previews close', async () => {
    const show = vi.fn(() => 7);
    const dismiss = vi.fn();
    let reply!: (value: DownloadPlace) => void;
    const lookup = (download: string) => download === id(1) ? Promise.resolve(place(1))
      : new Promise<DownloadPlace>((resolve) => { reply = resolve; });
    const deps = { me: 'me', place: lookup, show, dismiss, go: vi.fn() };
    const signal = new AbortController().signal;
    const hook = renderHook(({ items, scope }) => useDownloadToasts(items, deps, scope), {
      initialProps: { items: [note(0)] as NotificationItem[] | undefined, scope: signal as AbortSignal | null },
    });
    hook.rerender({ items: [note(1), note(0)], scope: signal });
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(show).toHaveBeenCalledOnce();
    hook.rerender({ items: [note(2), note(1), note(0)], scope: signal });
    hook.rerender({ items: undefined, scope: null });
    expect(dismiss).toHaveBeenCalledWith(7);
    await act(async () => reply(place(2)));
    expect(show).toHaveBeenCalledOnce();
  });

  it('shows each new delivered download once, and both buttons take the place from the hub', async () => {
    const s = setup();
    expect(s.show).not.toHaveBeenCalled(); // there before the page loaded
    const other = note(8, { link: '/backups' });
    await s.arrive(note(1), other, note(2, { read_at: '2026-12-25T12:01:00Z' }));
    expect(s.show).toHaveBeenCalledTimes(1);
    expect(s.ask.mock.calls).toEqual([[id(1)]]);
    const [t] = s.show.mock.calls[0]!;
    expect(t.title).toBe('f1.pdf is in your Files, under Downloads.');
    expect(t.actions.map((a) => [a.label, a.name])).toEqual([['Open', 'Open f1.pdf'], ['Show', 'Show f1.pdf in its folder']]);
    t.actions.forEach((a) => a.onClick());
    expect(s.go.mock.calls).toEqual([['/files?root=home%3Ame&path=%2FDownloads%2Ff1.pdf'], ['/files?root=home%3Ame&path=%2FDownloads%2Ff1.pdf&show=1']]);
    await s.arrive();
    await s.arrive(note(3, { link: `/files/downloads/${id(1)}` })); // a second line about the same download
    expect(s.show).toHaveBeenCalledTimes(1); // never twice
  });

  it('makes one message of five files at once', async () => {
    const s = setup();
    await s.arrive(note(1), note(2), note(3), note(4), note(5));
    expect(s.show).toHaveBeenCalledTimes(1);
    expect(s.titles()).toEqual(['5 files are in your Files, under Downloads.']);
    const [show] = [...s.open.values()][0]!.actions;
    expect([show!.label, show!.name]).toEqual(['Show', 'Show 5 files in Downloads']);
    show!.onClick();
    expect(s.go).toHaveBeenCalledWith('/files?root=home%3Ame&path=%2FDownloads');
  });

  it('keeps three files apart, joins the fourth within ten seconds, and starts again after that', async () => {
    const s = setup();
    for (const n of [1, 2, 3]) await s.arrive(note(n));
    expect(s.titles()).toHaveLength(3);
    await vi.advanceTimersByTimeAsync(9_000);
    await s.arrive(note(4));
    expect(s.titles()).toEqual(['4 files are in your Files, under Downloads.']);
    await vi.advanceTimersByTimeAsync(500);
    await s.arrive(note(5));
    expect(s.titles()).toEqual(['5 files are in your Files, under Downloads.']);
    await vi.advanceTimersByTimeAsync(10_001);
    await s.arrive(note(6));
    expect(s.titles().at(-1)).toBe('f6.pdf is in your Files, under Downloads.');
  });

  it('says why a file is held, with one button to its card, and never speaks of another person\'s file', async () => {
    const held = { state: 'held' as const, root: null, path: null, display_name: 'setup.exe', message: 'setup.exe is a program from the web. OneMind does not run it. It is held.' };
    const s = setup({ [id(1)]: place(1, { ...held, person_id: 'me' }), [id(2)]: place(2, { ...held, person_id: 'kid' }), [id(3)]: place(3, { state: 'gone', root: null, path: null }), [id(4)]: new Error('no answer') });
    await s.arrive(note(1), note(2), note(3), note(4));
    expect(s.titles()).toEqual([held.message]);
    const [only, ...rest] = [...s.open.values()][0]!.actions;
    expect([only!.label, only!.name, rest]).toEqual(['What now?', 'What now? setup.exe', []]);
    only!.onClick();
    expect(s.go).toHaveBeenCalledWith(`/files?download=${id(1)}`);
  });
});
