// SPDX-License-Identifier: Apache-2.0
import { EXPANDED_FROM, MEDIUM_FROM, windowClass } from './layout';

it('uses the Android window size classes at their exact edges', () => {
  expect(windowClass(360)).toBe('compact');
  expect(windowClass(MEDIUM_FROM - 1)).toBe('compact');
  expect(windowClass(MEDIUM_FROM)).toBe('medium');
  expect(windowClass(673)).toBe('medium'); // an unfolded Fold held in portrait
  expect(windowClass(EXPANDED_FROM - 1)).toBe('medium');
  expect(windowClass(EXPANDED_FROM)).toBe('expanded');
  expect(windowClass(1280)).toBe('expanded');
});

it('treats a bad width as the phone layout, never as a tablet', () => {
  expect(windowClass(NaN)).toBe('compact');
  expect(windowClass(-5)).toBe('compact');
  expect(windowClass(Infinity)).toBe('compact');
});
