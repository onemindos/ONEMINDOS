// SPDX-License-Identifier: Apache-2.0
// N3: the phone app on a tablet, an unfolded foldable and a resized window. The classes are Android's window size
// classes (compact under 600 dp, medium 600 to 839, expanded 840 and up), which iPad and Samsung DeX windows also
// fall into by width. From `medium` up, list-and-detail screens show both panes like the hub's split layout.
// The width is the window's, not the device's, so split-screen and a half-folded Fold behave correctly.
import { useWindowDimensions } from 'react-native';

export type WindowClass = 'compact' | 'medium' | 'expanded';

export const MEDIUM_FROM = 600;
export const EXPANDED_FROM = 840;
/** Reading width for single-column screens on a wide window (about 75 characters per line). */
export const READING_WIDTH = 720;

export function windowClass(width: number): WindowClass {
  if (!Number.isFinite(width) || width < MEDIUM_FROM) return 'compact';
  return width < EXPANDED_FROM ? 'medium' : 'expanded';
}

export function useWindowClass(): WindowClass {
  return windowClass(useWindowDimensions().width);
}

/** Two panes when there is room for a list of about 320 dp and a readable detail beside it. */
export function useTwoPane(): boolean {
  return useWindowClass() !== 'compact';
}
