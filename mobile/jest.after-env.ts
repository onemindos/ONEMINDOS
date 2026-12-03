// SPDX-License-Identifier: Apache-2.0
// A cold first run (CI, or after `npm ci`) transforms every module in parallel; findBy*'s 1 s default
// then times out on screens that are only waiting for the demo backend. 5 s (and testTimeout 20 s in
// package.json) keeps a cold CI run deterministic; a warm run finishes each screen test in about 1 s.
import { configure } from '@testing-library/react-native';
import { Dimensions } from 'react-native';

configure({ asyncUtilTimeout: 5000 });

// Every test starts in a phone-sized window (390 x 844 dp). React Native's default test window is 750 dp wide,
// which is a tablet to the layouts (src/ui/layout.ts), so without this a phone screen would render two-pane.
// Tests of the wide layouts set their own size with `Dimensions.set` and are reset here before the next test.
beforeEach(() => {
  const phone = { width: 390, height: 844, scale: 3, fontScale: 1 };
  Dimensions.set({ window: phone, screen: phone });
});
