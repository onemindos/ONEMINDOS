// SPDX-License-Identifier: Apache-2.0
// WO-131: the resting picture shows only when nobody is there. jsdom has no other windows, so the test says who has the
// keyboard: document.hasFocus() is answered here, and blur/focus are sent the way a browser sends them.
import { act, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';
import { AMBIENT_IDLE_MS, FRAME_LOOK_MS } from './ambientRules';

const MINUTE = 60_000;
let focused = true;

beforeEach(() => {
  focused = true;
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.spyOn(document, 'hasFocus').mockImplementation(() => focused);
  window.sessionStorage.setItem('onemind.kiosk', '1');
});
afterEach(() => {
  act(() => { window.dispatchEvent(new Event('focus')); }); // the page remembers a blur; the next test starts with the keyboard
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const resting = () => screen.queryByRole('status', { name: /OneMind ambient screen/ });
const pass = (ms: number) => act(async () => { vi.advanceTimersByTime(ms); });
const send = (type: string) => act(async () => { window.dispatchEvent(new Event(type)); });
const otherProgram = () => { focused = false; return send('blur'); };
const backToOneMind = () => { focused = true; return send('focus'); };

async function openHome() {
  const app = renderApp({ token: 'owner-demo' });
  await screen.findByRole('navigation', { name: 'Main' });
  return app;
}

it('does not start while another program or the app list has the keyboard', async () => {
  await openHome();
  await otherProgram();
  await pass(5 * MINUTE);
  expect(resting()).toBeNull();
});

it('starts the two minutes again when the OneMind window gets the keyboard back', async () => {
  await openHome();
  await pass(MINUTE);
  await otherProgram();
  await pass(5 * MINUTE);
  await backToOneMind();
  await pass(AMBIENT_IDLE_MS - 5000);
  expect(resting()).toBeNull();
  await pass(6000);
  expect(resting()).not.toBeNull();
});

it('goes away when another program comes to the front, and stays away', async () => {
  await openHome();
  await pass(AMBIENT_IDLE_MS + 1000);
  expect(resting()).not.toBeNull();
  await otherProgram();
  expect(resting()).toBeNull();
  await pass(5 * MINUTE);
  expect(resting()).toBeNull();
});

it('does not start when the desktop is drawn again behind another program', async () => {
  const app = await openHome();
  await otherProgram();
  app.unmount();
  await openHome();
  await pass(5 * MINUTE);
  expect(resting()).toBeNull();
});

it('is not started by the pointer passing over the window behind another program', async () => {
  await openHome();
  await otherProgram();
  await send('pointermove');
  await pass(5 * MINUTE);
  expect(resting()).toBeNull();
});

it('rests as before when a frame inside OneMind has the keyboard', async () => {
  await openHome();
  await send('blur'); // the frame takes it: the window is blurred, the document still has focus
  await pass(AMBIENT_IDLE_MS + 1000);
  expect(resting()).not.toBeNull();
});

it('notices another program that takes the keyboard from a frame, where no event reaches the page', async () => {
  await openHome();
  await send('blur');
  focused = false;
  await pass(5 * MINUTE);
  expect(resting()).toBeNull();
  focused = true;
  await pass(FRAME_LOOK_MS + AMBIENT_IDLE_MS - 5000);
  expect(resting()).toBeNull();
  await pass(6000);
  expect(resting()).not.toBeNull();
  focused = false;
  await pass(FRAME_LOOK_MS);
  expect(resting()).toBeNull();
});
