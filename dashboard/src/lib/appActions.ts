// SPDX-License-Identifier: Apache-2.0
import type { ContextAction } from '@onemind/ui';
import type { ActionType } from '../api/types';
import { onBox, type AppOpening, type OpenableApp } from '../data/adapters';
import type { Hub } from '../data/hub';

/** The management page and both tile menus use the same request review and availability. */
export function appActions(hub: Hub, app: OpenableApp, request: (type: ActionType, appId: string) => unknown) {
  const busy = hub.actionList.some(a => a.params.app_id === app.id &&
    ['requested', 'awaiting_approval', 'accepted', 'dispatched'].includes(a.state));
  const present = onBox(app) && app.status !== 'removing';
  const blocked = hub.canRequest === 'no' ? 'This account cannot ask for app changes.'
    : busy ? 'A request for this app is waiting.'
      : hub.apps.error || hub.freshness !== 'live' ? 'Waiting for a current answer from your box.' : undefined;
  const unavailable = blocked ?? (!present ? 'This app is no longer available to manage.' : undefined);
  const stopped = app.status === 'stopped';
  const action = (label: string, type: ActionType, reason = unavailable): ContextAction =>
    ({ label, unavailable: reason, run: () => void request(type, app.id) });
  return {
    busy, present, blocked,
    restart: action('Restart', 'app.restart', unavailable ?? (stopped ? 'The app is stopped.' : undefined)),
    toggle: stopped ? action('Start', 'app.start') : action('Stop', 'app.stop'),
    update: action('Review update', 'app.update', unavailable ?? (stopped ? 'The app is stopped.' : undefined)),
    remove: action('Remove…', 'app.remove'),
  };
}

export function appMenuActions(hub: Hub, app: OpenableApp | undefined, how: AppOpening | undefined,
  open: () => void, settings: () => void, request: (type: ActionType, appId: string) => unknown): ContextAction[] {
  const why = how && 'reason' in how ? how.reason : undefined;
  const unavailable = how?.kind === 'not-running' || how?.kind === 'no-page' ? why : undefined;
  const actions: ContextAction[] = [{ label: 'Open', run: open, unavailable, description: why }];
  if (app && onBox(app) && hub.canRequest === 'yes') {
    const { restart, toggle, remove } = appActions(hub, app, request);
    actions.push({ label: 'App settings', run: settings }, restart, toggle, remove);
  }
  return actions;
}
