// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it, vi } from 'vitest';
import { routeFor } from '../../shell/wm/ScreenRoutes';
import { toRoute } from '../../shell/routes';
import { SCREENS } from '../registry';
import { homeCards, moveCard, saveHomeCards } from './document';

describe('Home cards', () => {
  const widgets = [{ id: 'sys:files', size: 'regular' as const }, { id: 'node:test', size: 'large' as const }];

  it('opens Home in a managed window through the shell route', () => {
    expect(SCREENS.find(screen => screen.id === 'home')).toMatchObject({ path: '/', extra: [{ path: '/home' }] });
    expect(toRoute('/home')).toBe('/home');
    expect(routeFor('/home')?.window).toBe('home');
    expect(routeFor('/')).toBeUndefined();
  });

  it('retains a configured Home and moves cards without changing their size', () => {
    expect(homeCards({ widgets }, [])).toBe(widgets);
    expect(moveCard(widgets, 1, 0)).toEqual([widgets[1], widgets[0]]);
    expect(moveCard(widgets, 0, 2)).toBe(widgets);
  });

  it('saves the cards with the latest document and ETag', async () => {
    const home = { version: 3 as const, layout: 'desktop' as const, widgets, dock: ['sys:apps'], recent: ['sys:map'] };
    const save = vi.fn().mockResolvedValue({ home, etag: '"new"' });
    await saveHomeCards({ get: async () => ({ home, etag: '"latest"' }), save }, widgets, [widgets[0]!]);
    expect(save).toHaveBeenCalledWith({ ...home, widgets: [widgets[0]] }, '"latest"');
  });

  it('rejects a simultaneous change to the same cards', async () => {
    const save = vi.fn();
    await expect(saveHomeCards({ get: async () => ({ home: { version: 3, layout: 'desktop', widgets }, etag: '"latest"' }), save }, [], widgets))
      .rejects.toThrow('Someone changed these cards');
    expect(save).not.toHaveBeenCalled();
  });
});
