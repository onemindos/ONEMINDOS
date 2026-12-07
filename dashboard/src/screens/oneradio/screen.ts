// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

// OneRadio (founder 2026-12-06): ham radio and LoRa on the box, from GET /v1/oneradio.
const screen: ScreenDef = {
  id: 'oneradio', path: '/oneradio', title: 'OneRadio', icon: 'network', section: 'Your box', order: 78,
  hue: ['#c2542d', '#7a2f17'], pro: true,
  load: () => import('../../pages/OneRadio').then((m) => ({ default: m.OneRadio })),
};
export default screen;
