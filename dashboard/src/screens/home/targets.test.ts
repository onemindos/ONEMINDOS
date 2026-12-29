// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from 'vitest';
import { SCREENS } from '../registry';
import { routeFor } from '../../shell/wm/ScreenRoutes';
import { localOnly, localTargetValid, targetCardId, windowTarget } from './targets';

describe('Add to Home routes', () => {
  it('opens Home in a managed window while the root and Apps remain distinct', () => {
    const screen = SCREENS.find(entry => entry.id === 'home');
    expect(screen?.path).toBe('/');
    expect(screen?.extra?.some(entry => entry.path === '/home')).toBe(true);
    expect(routeFor('/home')?.window).toBe('home');
    const apps = SCREENS.find(entry => entry.id === 'apps');
    expect(apps?.path).toBeDefined();
    expect(routeFor(apps!.path)?.window).toBe('apps');
    expect(windowTarget('/home', 'pro', 'owner')).toBeUndefined();
  });

  it('honours page permissions and persists only typed references', () => {
    expect(windowTarget('/settings/permissions', 'simple', 'child')).toBeUndefined();
    expect(windowTarget('/settings/appearance', 'pro', 'owner')).toEqual({ kind: 'settings', id: 'appearance' });
    expect(windowTarget('/fabric/joined/vm%3Atest', 'pro', 'adult')).toEqual({ kind: 'machine', id: 'vm:test' });
    expect(windowTarget('//example.com/files', 'pro', 'owner')).toBeUndefined();
    const file = targetCardId({ kind: 'file', location: { root: 'shared', path: '/Read me.txt' } });
    expect(file).toBe('file:root=shared&path=%2FRead+me.txt');
    expect(localOnly(file!)).toBe(true);
    expect(localTargetValid(file!)).toBe(true);
    expect(localTargetValid('file:root=shared&path=%2F..%2FRead+me.txt')).toBe(false);
  });
});
