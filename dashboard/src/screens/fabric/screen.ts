// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

// Everything that belongs to this OneMind, in one app (2026-12-26): what joined, what runs on it, NATS, logs and secrets.
// The pages it was made of keep their addresses and their permissions; each is a screen with `partOf: 'fabric'`.
const screen: ScreenDef = {
  id: 'fabric',
  path: '/fabric',
  title: 'Fabric',
  icon: 'hub',
  section: 'Your box',
  order: 60,
  dock: 7,
  hue: ['#3f7fc4', '#1d4270'],
  words: ['nodes', 'computers', 'machines', 'virtual machines', 'devices', 'phones', 'robots', 'drones', 'sensors', 'NATS', 'engine', 'control hub', 'OneFleet', 'fleet', 'add a machine', 'logs', 'secrets'],
  load: () => import('../../pages/fabric/app/FabricApp').then((m) => ({ default: m.FabricApp })),
  extra: [{ path: '/fabric/:part' }, { path: '/fabric/joined/:thing' }],
};
export default screen;
