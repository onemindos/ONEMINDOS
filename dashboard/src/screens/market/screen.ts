// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'market',
  path: '/market',
  title: 'Market',
  icon: 'apps',
  section: 'primary',
  order: 20,
  dock: 5,
  hue: ['#6d84ff', '#3340c4'],
  load: () => import('../../pages/Market').then((m) => ({ default: m.Market })),
  extra: [
    { path: '/market/requests', load: () => import('../../pages/market/MarketRequests').then((m) => ({ default: m.MarketRequests })) },
    { path: '/market/catalogue', load: () => import('../../pages/market/MarketCatalogue').then((m) => ({ default: m.MarketCatalogue })) },
    { path: '/market/:appId' },
    { path: '/built-in', load: () => import('../../pages/BuiltIn').then((m) => ({ default: m.BuiltInTab })) },
    { path: '/sources', load: () => import('../../pages/AppSources').then((m) => ({ default: m.Sources })), owner: 'Community sources' },
    { path: '/custom', load: () => import('../../pages/AppCustom').then((m) => ({ default: m.CustomApps })), owner: 'Custom apps' },
    // The old convert-only Compose import is folded into the plan flow (POST /v1/deploy/compose/plan); the address stays.
    { path: '/compose', load: () => import('../../pages/market/BringAnyApp').then((m) => ({ default: m.BringAnyApp })), owner: 'Bring any app' },
    { path: '/bring', load: () => import('../../pages/market/BringAnyApp').then((m) => ({ default: m.BringAnyApp })), owner: 'Bring any app' },
    { path: '/kits', load: () => import('../../pages/market/Kits').then((m) => ({ default: m.Kits })) },
    { path: '/kits/:kitId', load: () => import('../../pages/market/Kits').then((m) => ({ default: m.Kits })) },
  ],
};
export default screen;
