// SPDX-License-Identifier: Apache-2.0
/**
 * What kind of input an XRInputSource is (issue #816), decided from what the source reports at run
 * time, never from the browser's user agent: a headset can switch between controllers and hands in
 * the middle of a session, and the same page runs on a Quest, a Pico or a desktop emulator.
 *
 * - 'controller': a tracked pointer with no hand joints (trigger selects, grip grabs).
 * - 'hand': a tracked pointer with hand joints, or one whose input profile says it is a hand
 *   (a session that was not granted 'hand-tracking' still gets the pinch, without joints).
 * - 'ignored': gaze, screen taps and transient pointers (gaze-and-pinch). Looking at something or
 *   tapping a phone screen in AR never selects or grabs the twin.
 */
export type SourceKind = 'controller' | 'hand' | 'ignored';

/** The narrow part of XRInputSource this layer reads. */
export interface InputSourceLike {
  targetRayMode: string;
  handedness: string;
  profiles: readonly string[];
  hand?: unknown;
  gamepad?: { buttons: ReadonlyArray<{ pressed: boolean }> } | null;
}

export function sourceKind(source: InputSourceLike): SourceKind {
  if (source.targetRayMode !== 'tracked-pointer') return 'ignored';
  if (source.hand || source.profiles.some(p => p === 'generic-hand' || p.endsWith('-hand'))) return 'hand';
  return 'controller';
}

/**
 * On a hand, gamepad button 4 is the system menu gesture: a pinch with the palm turned up toward
 * the face (Meta Quest Browser, "webxr-hands"; IWER emulates it the same way). That pinch belongs
 * to the browser, so this layer neither selects nor grabs with it.
 */
export const HAND_MENU_BUTTON = 4;

export function isSystemGesture(source: InputSourceLike): boolean {
  return sourceKind(source) === 'hand' && source.gamepad?.buttons[HAND_MENU_BUTTON]?.pressed === true;
}

/** "controller-right", "hand-left": how the status line names a source. */
export function sourceLabel(source: InputSourceLike): string {
  return `${sourceKind(source)}-${source.handedness}`;
}
