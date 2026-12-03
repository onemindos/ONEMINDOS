// SPDX-License-Identifier: Apache-2.0
import { makeActions } from '../api/fixtures';
import { ApiError, type Action, type AlertRecord } from '../api/types';
import { agentTasks, discSignals, modeNow, somethingWaits, stopLabel, unreachable } from './signals';

const idle = { listening: false, answering: false, movingIn: undefined };
const alert = (over: Partial<AlertRecord>): AlertRecord => ({
  id: 'a1', type: 'disk', severity: 'critical', title: 't', body: 'b', state: 'open', opened_at: '2026-12-02T10:00:00Z', fix: null, ...over,
});
const act = (state: Action['state'], kind: 'agent' | 'person' = 'agent'): Action =>
  ({ ...makeActions(Date.now())[0]!, id: `${state}-${kind}`, state, requested_by: { id: 'x', kind } });

describe('what the disc reads from the box', () => {
  it('waits for a pending decision or an open critical alert, not for warnings or closed alerts', () => {
    expect(somethingWaits([act('awaiting_approval')], [])).toBe(true);
    expect(somethingWaits([], [alert({})])).toBe(true);
    expect(somethingWaits([], [alert({ severity: 'warning' }), alert({ state: 'resolved' }), alert({ severity: 'info' })])).toBe(false);
    expect(somethingWaits(undefined, undefined)).toBe(false);
    expect(somethingWaits([act('succeeded')], [])).toBe(false);
  });

  it('counts agent work in flight only: accepted or dispatched, requested by an agent', () => {
    const list = [act('accepted'), act('dispatched'), act('awaiting_approval'), act('succeeded'), act('accepted', 'person')];
    expect(agentTasks(list).map((a) => a.state)).toEqual(['accepted', 'dispatched']);
    expect(agentTasks(undefined)).toEqual([]);
  });

  it('is unreachable only when the network failed, not when the box answered with an error', () => {
    expect(unreachable(new ApiError(0, 'network', 'offline'))).toBe(true);
    expect(unreachable(new ApiError(403, 'permission_denied', 'no'))).toBe(false);
    expect(unreachable(new ApiError(500, 'unknown', 'oops'))).toBe(false);
    expect(unreachable(undefined)).toBe(false);
  });

  it('reads an Omni that has run out as the mode before it', () => {
    const now = Date.parse('2026-12-02T12:00:00Z');
    expect(modeNow({ mode: 'omni', expires_at: '2026-12-02T12:10:00Z', previous_mode: 'night' }, now)).toBe('omni');
    expect(modeNow({ mode: 'omni', expires_at: '2026-12-02T11:50:00Z', previous_mode: 'night' }, now)).toBe('night');
    expect(modeNow({ mode: 'omni', expires_at: null }, now)).toBe('calm');
    expect(modeNow({ mode: 'focus' }, now)).toBe('focus');
    expect(modeNow(undefined, now)).toBeUndefined();
  });

  it('draws Stopped from the kill switch or any active Stop, and names it', () => {
    const now = Date.now();
    expect(discSignals({ kill: { on: true } }, idle, now).stopActive).toBe(true);
    expect(discSignals({ kill: { on: false }, stops: [{ active: false }] }, idle, now).stopActive).toBe(false);
    expect(discSignals({ stops: [{ active: true, scope: { kind: 'everything' } }] }, idle, now).stopActive).toBe(true);
    expect(stopLabel({ stops: [{ active: true, scope: { kind: 'everything' } }] })).toBe('Everything');
    expect(stopLabel({ stops: [{ active: true, scope: { kind: 'category', id: 'agents' } }] })).toBe('agents');
    expect(stopLabel({ kill: { on: true } })).toBe('AI agents');
    expect(stopLabel({})).toBeUndefined();
  });

  it('carries the phone-side signals through, and has nothing invented when they are unset', () => {
    const now = Date.now();
    const s = discSignals({}, { listening: true, answering: true, movingIn: 0.3 }, now);
    expect([s.listening, s.answering, s.movingIn]).toEqual([true, true, 0.3]);
    const calm = discSignals({}, idle, now);
    expect([calm.stopActive, calm.waiting, calm.aiWorking, calm.movingIn, calm.reachable]).toEqual([false, false, false, undefined, true]);
  });
});
