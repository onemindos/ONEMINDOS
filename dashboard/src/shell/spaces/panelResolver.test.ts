// SPDX-License-Identifier: Apache-2.0
import { expect, it } from 'vitest';
import { availableSpaceKits, SPACE_KITS } from './kits';
import { panelChoices, resolvePanel, type PanelAccess } from './panelResolver';

const owner = { view: 'pro', role: 'owner' } satisfies PanelAccess;
const adult = { view: 'pro', role: 'adult' } satisfies PanelAccess;
const guest = { view: 'simple', role: 'guest' } satisfies PanelAccess;

it('offers only complete kits, with every tab openable through the picker for that role', () => {
  for (const access of [owner, adult, guest]) {
    const offered = availableSpaceKits(access);
    const choices = new Set(panelChoices(access).map(screen => screen.id));
    expect(offered.map(kit => kit.name)).toContain('Blank');
    for (const kit of offered) {
      for (const tab of kit.panels?.flat() ?? []) {
        expect(choices.has(tab), `${kit.name}: ${tab}`).toBe(true);
      }
    }
  }
  expect(SPACE_KITS.find(kit => kit.name === 'Family')).toBeDefined();
  expect(availableSpaceKits(owner).map(kit => kit.name)).not.toContain('Family');
  expect(availableSpaceKits(owner).map(kit => kit.name)).toContain('Health');
  expect(availableSpaceKits(adult).map(kit => kit.name)).not.toContain('Health');
});

it('checks access for saved tabs and refuses window paths whose detail would be lost', () => {
  expect(resolvePanel('approvals', owner)?.path).toBe('/approvals');
  expect(resolvePanel('approvals', adult)).toBeUndefined();
  expect(resolvePanel('cameras', guest)).toBeUndefined();
  expect(resolvePanel('troubleshoot', adult)).toBeUndefined();
  expect(resolvePanel('cameras', owner)?.path).toBe('/cameras');
  expect(resolvePanel('spaces', owner)).toBeUndefined();
  expect(resolvePanel('projects', owner)?.path).toBe('/projects');
  expect(resolvePanel('machines', owner, '/machines')).toBeDefined();
  expect(resolvePanel('machines', owner, '/machines/my-box')).toBeUndefined();
  expect(resolvePanel('map', owner, '/map?site=my-site')).toBeUndefined();
  expect(resolvePanel('app', owner, '/apps/notes')).toBeUndefined();
});
