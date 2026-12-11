// SPDX-License-Identifier: Apache-2.0
/**
 * /spatial input (issue #816) on the real e2e hub under an emulated Quest Pro and Quest 3 (IWER,
 * lib/xr.ts). Inside a running session the spec scripts the controllers and the hands: trigger and
 * pinch select, the grip and a dragged pinch grab, two grabs scale and turn the twin, and the palm-up
 * system pinch is left to the browser. The page's input status (data attributes on
 * data-testid="spatial-input") shows what the input layer did.
 *
 * The hard line: input moves the view, it never starts an action. Every request the page sends while
 * the inputs are scripted is recorded, and the test fails on any write and on any request to an
 * action or approval route. By hand, the same steps on a real Quest Pro are the device proof the pull
 * request asks for (needs:device-proof).
 */
import { expect, test, type Page } from '@playwright/test';
import { hubEnv, type HubEnv } from '../lib/env';
import { signIn } from '../lib/session';
import { HEADSETS, emulateHeadset, exitFromHeadset, type Headset } from '../lib/xr';

const env = hubEnv();
const E = env as HubEnv;
test.skip('missing' in env, 'missing' in env ? env.missing : '');

/** One scripted input step, run in the page between frames of the session. */
type Step =
  | { mode: 'controller' | 'hand' }
  | { move: 'left' | 'right'; to: [number, number, number]; hand?: boolean }
  | { apart: [[number, number, number], [number, number, number]]; hand?: boolean } // left and right in the same frame
  | { button: 'trigger' | 'squeeze'; side: 'left' | 'right'; value: 0 | 1 }
  | { pinch: 'left' | 'right'; value: 0 | 1 }
  | { gesture: 'menu'; side: 'left' | 'right'; value: 0 | 1 };

/** Runs the steps in the emulated headset, two session frames after each (IWER applies inputs on frames). */
async function drive(page: Page, steps: Step[]): Promise<void> {
  await page.evaluate(async steps => {
    interface Tracked {
      position: { set(x: number, y: number, z: number): void };
      updateButtonValue(id: string, v: number): void; updatePinchValue(v: number): void; updateGestureButton(id: string, v: number): void;
    }
    const { device } = (window as unknown as { __onemindXR: { device: {
      activeSession?: { requestAnimationFrame(cb: () => void): number }; primaryInputMode: string;
      controllers: Record<string, Tracked>; hands: Record<string, Tracked>;
    } } }).__onemindXR;
    const session = device.activeSession;
    if (!session) throw new Error('no immersive session is running');
    const frames = (n: number) => new Promise<void>(resolve => {
      let left = n;
      const tick = () => (--left <= 0 ? resolve() : void session.requestAnimationFrame(tick));
      session.requestAnimationFrame(tick);
    });
    for (const step of steps) {
      if ('mode' in step) device.primaryInputMode = step.mode;
      else if ('move' in step) (step.hand ? device.hands : device.controllers)[step.move]!.position.set(...step.to);
      else if ('apart' in step) {
        const pair = step.hand ? device.hands : device.controllers;
        pair.left!.position.set(...step.apart[0]);
        pair.right!.position.set(...step.apart[1]);
      }
      else if ('button' in step) device.controllers[step.side]!.updateButtonValue(step.button, step.value);
      else if ('pinch' in step) device.hands[step.pinch]!.updatePinchValue(step.value);
      else device.hands[step.side]!.updateGestureButton(step.gesture, step.value);
      await frames(2);
    }
  }, steps);
}

/** Requests sent while the inputs are scripted: writes, and anything aimed at an action or approval. */
function recordActions(page: Page) {
  const seen: string[] = [];
  page.on('request', r => {
    const { pathname } = new URL(r.url());
    if (!['GET', 'HEAD', 'OPTIONS'].includes(r.method()) || /\/(actions?|approvals?|commands?)(\/|$)/.test(pathname)) seen.push(`${r.method()} ${pathname}`);
  });
  return seen;
}

const status = (page: Page) => page.getByTestId('spatial-input');
const num = async (page: Page, name: string) => Number(await status(page).getAttribute(`data-${name}`));

for (const headset of Object.keys(HEADSETS) as Headset[]) {
  test.describe(HEADSETS[headset].name, () => {
    test('controllers and hands select, grab, scale and turn the twin, and never reach an action', async ({ page }) => {
      await emulateHeadset(page, headset);
      await signIn(page, E.ownerToken);
      await page.goto('/spatial');
      await expect(status(page)).toHaveAttribute('data-active', 'false');
      const enter = page.getByRole('button', { name: 'Enter VR' });
      await expect(enter).toBeEnabled();
      await enter.click();
      await expect(page.getByTestId('frame-stats')).toHaveAttribute('data-mode', 'immersive-vr');
      await expect(status(page)).toHaveAttribute('data-active', 'true');
      const actions = recordActions(page);
      await expect(status(page)).toHaveAttribute('data-scale', '1.00');

      // Controllers: the trigger selects (the twin is empty until #773, so nothing is hit).
      await drive(page, [{ mode: 'controller' }, { button: 'trigger', side: 'right', value: 1 }, { button: 'trigger', side: 'right', value: 0 }]);
      await expect(status(page)).toHaveAttribute('data-selects', '1');
      await expect(status(page)).toHaveAttribute('data-last', 'controller-right');
      await expect(status(page)).toHaveAttribute('data-grabs', '0');

      // The grip grabs and moves the twin 20 cm to the right.
      const x0 = await num(page, 'x');
      await drive(page, [
        { move: 'right', to: [0.25, 1.5, -0.4] }, { button: 'squeeze', side: 'right', value: 1 },
        { move: 'right', to: [0.45, 1.5, -0.4] }, { button: 'squeeze', side: 'right', value: 0 },
      ]);
      await expect(status(page)).toHaveAttribute('data-holding', '0');
      expect(await num(page, 'x') - x0).toBeCloseTo(0.2, 2);
      await expect(status(page)).toHaveAttribute('data-scale', '1.00');

      // Both grips: hands twice as far apart scale the twin by two; turning them a quarter turn turns it.
      await drive(page, [
        { move: 'left', to: [-0.25, 1.5, -0.4] }, { move: 'right', to: [0.25, 1.5, -0.4] },
        { button: 'squeeze', side: 'left', value: 1 }, { button: 'squeeze', side: 'right', value: 1 },
        { move: 'left', to: [-0.5, 1.5, -0.4] }, { move: 'right', to: [0.5, 1.5, -0.4] },
      ]);
      await expect(status(page)).toHaveAttribute('data-holding', '2');
      await expect(status(page)).toHaveAttribute('data-scale', '2.00');
      await drive(page, [
        { move: 'left', to: [0, 1.5, 0.1] }, { move: 'right', to: [0, 1.5, -0.9] },
        { button: 'squeeze', side: 'left', value: 0 }, { button: 'squeeze', side: 'right', value: 0 },
      ]);
      await expect(status(page)).toHaveAttribute('data-holding', '0');
      await expect(status(page)).toHaveAttribute('data-yaw', '90');
      await expect(status(page)).toHaveAttribute('data-scale', '2.00');
      await expect(status(page)).toHaveAttribute('data-selects', '1'); // grabbing never selected

      // Hands: a pinch tap selects; two pinches dragged apart scale.
      await drive(page, [{ mode: 'hand' }, { pinch: 'left', value: 1 }, { pinch: 'left', value: 0 }]);
      await expect(status(page)).toHaveAttribute('data-selects', '2');
      await expect(status(page)).toHaveAttribute('data-last', 'hand-left');
      await drive(page, [
        { move: 'left', to: [-0.2, 1.4, -0.4], hand: true }, { move: 'right', to: [0.2, 1.4, -0.4], hand: true },
        { pinch: 'left', value: 1 }, { pinch: 'right', value: 1 },
        { apart: [[-0.4, 1.4, -0.4], [0.4, 1.4, -0.4]], hand: true }, // both pinches turn into grabs together
        { pinch: 'left', value: 0 }, { pinch: 'right', value: 0 },
      ]);
      await expect(status(page)).toHaveAttribute('data-holding', '0');
      await expect(status(page)).toHaveAttribute('data-scale', '4.00');
      await expect(status(page)).toHaveAttribute('data-selects', '2');

      // The palm-up menu pinch is the browser's: no select, no grab.
      const grabs = await num(page, 'grabs');
      await drive(page, [
        { gesture: 'menu', side: 'left', value: 1 }, { pinch: 'left', value: 1 },
        { move: 'left', to: [-0.6, 1.4, -0.4], hand: true }, { pinch: 'left', value: 0 }, { gesture: 'menu', side: 'left', value: 0 },
        { mode: 'controller' },
      ]);
      await expect(status(page)).toHaveAttribute('data-ignored', '1');
      await expect(status(page)).toHaveAttribute('data-selects', '2');
      expect(await num(page, 'grabs')).toBe(grabs);
      await expect(status(page)).toHaveAttribute('data-scale', '4.00');

      expect(actions, 'an input path reached a write or an action route').toEqual([]);
      await exitFromHeadset(page);
      await expect(status(page)).toHaveAttribute('data-active', 'false');
    });
  });
}
