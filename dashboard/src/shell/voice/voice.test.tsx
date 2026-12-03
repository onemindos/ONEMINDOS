// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen } from '@testing-library/react';
import type { PaletteCommand } from '@onemind/ui';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { HttpApi, type FetchLike } from '../../api/client';
import { ApiError } from '../../api/types';
import { RunBar } from '../RunBar';
import { KEYMAP } from '../keys/keymap';
import { cleanSpoken, promptLabels, resolveSpoken } from './spoken';
import { MAX_CLIP_MS, talkNote } from './usePushToTalk';

const RESTART: PaletteCommand = { id: 'req:restart:nextcloud', group: 'Requests', title: 'Request restart of Nextcloud', keywords: ['restart', 'nextcloud'], icon: 'updates', request: { type: 'app.restart', params: { app_id: 'nextcloud' } } };
const OPEN: PaletteCommand = { id: 'go:nodes', group: 'Go to', title: 'Nodes', icon: 'nodes', href: '#/nodes' };
const APPROVAL: PaletteCommand = { id: 'approval:a1', group: 'Approvals', title: 'Approve: Restart Nextcloud', icon: 'approvals', href: '#/approvals/a1' };
const ALL = [RESTART, OPEN, APPROVAL];

const voiceCommand = vi.fn<(clip: Blob, labels: string[]) => Promise<string>>();
vi.mock('../../session', () => ({ useSignedIn: () => ({ api: { voiceCommand } }) }));

class FakeRecorder {
  static last: FakeRecorder | undefined;
  state = 'inactive';
  mimeType = 'audio/webm';
  ondataavailable: ((e: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  stopped = 0;
  constructor() { FakeRecorder.last = this; }
  start() { this.state = 'recording'; }
  stop() { this.stopped++; this.state = 'inactive'; this.ondataavailable?.({ data: new Blob([new Uint8Array([0x1a, 0x45, 0xdf, 0xa3])]) }); this.onstop?.(); }
}
const track = { stop: vi.fn() };

beforeEach(() => {
  voiceCommand.mockReset();
  track.stop.mockReset();
  FakeRecorder.last = undefined;
  vi.stubGlobal('MediaRecorder', FakeRecorder);
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: vi.fn(async () => ({ getTracks: () => [track] })) } });
});
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); });

const flush = () => act(async () => { await Promise.resolve(); await Promise.resolve(); });
function bar(onRun = vi.fn(), onOpen = vi.fn(), waiting: { id: string; type: string; appId?: string }[] = []) {
  render(<RunBar commands={ALL} waiting={waiting} onRun={onRun} onOpen={onOpen} />);
  return { onRun, onOpen, mic: screen.getByRole('button', { name: /hold to talk/i }) };
}

describe('transcript to command resolution', () => {
  it('drops filler words and resolves like a typed line', () => {
    expect(cleanSpoken('Restart Nextcloud now.')).toBe('restart nextcloud');
    expect(resolveSpoken('Restart Nextcloud now', ALL, [])).toEqual({ kind: 'run', command: RESTART });
    expect(resolveSpoken('Please open the nodes', ALL, [])).toEqual({ kind: 'run', command: OPEN });
    expect(resolveSpoken('what is the weather', ALL, []).kind).toBe('none');
  });

  it('opens the request already waiting in Approvals instead of filing a second', () => {
    const r = resolveSpoken('restart nextcloud now', ALL, [{ id: 'a9', type: 'app.restart', appId: 'nextcloud' }]);
    expect(r).toMatchObject({ kind: 'existing', href: '/approvals/a9' });
  });

  it('hands Whisper the palette titles, never an approval entry', () => {
    expect(promptLabels(ALL)).toEqual(['Request restart of Nextcloud', 'Nodes']);
  });
});

describe('voice never approves', () => {
  it.each(['approve it', 'yes approve', 'confirm', 'go ahead and approve the restart', 'deny it', 'approve restart nextcloud now'])('refuses "%s"', (said) => {
    expect(resolveSpoken(said, ALL, [])).toEqual({ kind: 'refused' });
  });

  it('shows the refusal and runs nothing when the box heard "approve"', async () => {
    voiceCommand.mockResolvedValue('Approve the restart');
    const { onRun, onOpen, mic } = bar();
    fireEvent.pointerDown(mic);
    await flush();
    fireEvent.pointerUp(mic);
    await flush();
    expect(screen.getByRole('status')).toHaveTextContent('Voice cannot approve or confirm');
    expect(onRun).not.toHaveBeenCalled();
    expect(onOpen).not.toHaveBeenCalled();
  });

  it('the keymap has no spoken or held approve entry', () => {
    expect(KEYMAP.filter((e) => /approv/i.test(`${e.id} ${e.description}`))).toEqual([]);
  });
});

describe('hold to talk in the Run bar', () => {
  it('holding the mic and saying "Restart Nextcloud now" hands the request to the reviewed path, marked as spoken', async () => {
    voiceCommand.mockResolvedValue('Restart Nextcloud now.');
    const { onRun, mic } = bar();
    fireEvent.pointerDown(mic);
    await flush();
    expect(mic).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('status')).toHaveTextContent('Listening');
    fireEvent.pointerUp(mic);
    await flush();
    expect(voiceCommand).toHaveBeenCalledTimes(1);
    const [clip, labels] = voiceCommand.mock.calls[0]!;
    expect(clip.size).toBeGreaterThan(0);
    expect(labels).toEqual(['Request restart of Nextcloud', 'Nodes']);
    expect(onRun).toHaveBeenCalledWith(RESTART, 'Restart Nextcloud now.');
    expect(track.stop).toHaveBeenCalled(); // the microphone is released
  });

  it('opens a screen by voice without any request', async () => {
    voiceCommand.mockResolvedValue('nodes');
    const { onRun, mic } = bar();
    fireEvent.pointerDown(mic);
    await flush();
    fireEvent.pointerUp(mic);
    await flush();
    expect(onRun).toHaveBeenCalledWith(OPEN, 'nodes');
  });

  it('the talk key (Alt V) starts on key down and sends on key up', async () => {
    voiceCommand.mockResolvedValue('nodes');
    const { onRun } = bar();
    fireEvent.keyDown(window, { key: 'v', code: 'KeyV', altKey: true });
    await flush();
    fireEvent.keyDown(window, { key: 'v', code: 'KeyV', altKey: true, repeat: true });
    expect(FakeRecorder.last?.state).toBe('recording');
    fireEvent.keyUp(window, { key: 'v', code: 'KeyV' });
    await flush();
    expect(voiceCommand).toHaveBeenCalledTimes(1);
    expect(onRun).toHaveBeenCalledTimes(1);
  });

  it('stops by itself after 15 seconds', async () => {
    vi.useFakeTimers();
    voiceCommand.mockResolvedValue('');
    const { mic } = bar();
    fireEvent.pointerDown(mic);
    await flush();
    expect(MAX_CLIP_MS).toBe(15_000);
    await act(async () => { vi.advanceTimersByTime(MAX_CLIP_MS - 1); });
    expect(FakeRecorder.last?.stopped).toBe(0);
    await act(async () => { vi.advanceTimersByTime(1); });
    expect(FakeRecorder.last?.stopped).toBe(1);
  });

  it('letting go before the microphone opened records nothing', async () => {
    const { mic } = bar();
    fireEvent.pointerDown(mic);
    fireEvent.pointerUp(mic);
    await flush();
    expect(FakeRecorder.last).toBeUndefined();
    expect(track.stop).toHaveBeenCalled();
    expect(voiceCommand).not.toHaveBeenCalled();
  });

  it('says so when the box has no Whisper worker, and the typed path still works', async () => {
    voiceCommand.mockRejectedValue(new ApiError(503, 'unavailable', 'x', 'engine_unavailable'));
    const { mic } = bar();
    fireEvent.pointerDown(mic);
    await flush();
    fireEvent.pointerUp(mic);
    await flush();
    expect(screen.getByRole('status')).toHaveTextContent('needs the local Whisper worker');
    expect(talkNote(new DOMException('no', 'NotAllowedError'))).toMatch(/blocked/);
  });

  it('shows no mic where the browser cannot record', () => {
    vi.stubGlobal('MediaRecorder', undefined);
    render(<RunBar commands={ALL} waiting={[]} onRun={vi.fn()} onOpen={vi.fn()} />);
    expect(screen.queryByRole('button', { name: /hold to talk/i })).toBeNull();
  });
});

describe('the gateway client', () => {
  it('posts the clip once as JSON, with the palette titles and an Idempotency-Key, and returns text only', async () => {
    const fetchFn = vi.fn<FetchLike>(async () => new Response(JSON.stringify({ text: 'restart nextcloud' }), { status: 200, headers: { 'Content-Type': 'application/json' } }));
    const api = new HttpApi({ token: 'test-only', fetchFn });
    const text = await api.voiceCommand(new Blob([new Uint8Array([1, 2, 3])]), ['Nodes']);
    expect(text).toBe('restart nextcloud');
    const [url, init] = fetchFn.mock.calls[0]!;
    expect(new URL(url).pathname).toBe('/v1/voice/command');
    expect(JSON.parse(init!.body as string)).toEqual({ audio_base64: 'AQID', labels: ['Nodes'] });
    expect(JSON.stringify(init!.headers)).toMatch(/idempotency-key/i);
  });

  it('files a spoken request with input: voice, and a typed one without it', async () => {
    const reply = (body: { idempotency_key: string; type: string; params: object; expires_at: string }) => new Response(JSON.stringify({ id: 'a1', state: 'awaiting_approval', ...body }), { status: 201 });
    const fetchFn = vi.fn<FetchLike>(async (_u, init) => reply(JSON.parse(init!.body as string)));
    const api = new HttpApi({ token: 'test-only', fetchFn });
    const base = { type: 'app.restart' as const, params: { app_id: 'nextcloud' }, expires_at: new Date(Date.now() + 3600_000).toISOString() };
    await api.createAction({ ...base, input: 'voice', idempotency_key: 'k1' });
    await api.createAction({ ...base, idempotency_key: 'k2' });
    expect(JSON.parse(fetchFn.mock.calls[0]![1]!.body as string).input).toBe('voice');
    expect(JSON.parse(fetchFn.mock.calls[1]![1]!.body as string)).not.toHaveProperty('input');
  });
});
