// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen } from '@testing-library/react-native';
import { ConnectScreen } from '../screens/ConnectScreen';
import { SessionProvider } from '../session';
import type { Connection } from '../storage';
import { v0Api } from '../test/fakes';
import { forgetPin, wasUsed } from './pair';
import { caSha256 } from './trust';

let mockCanAskAgain = true;
jest.mock('expo-camera', () => ({
  useCameraPermissions: () => [{ granted: false, canAskAgain: mockCanAskAgain }, jest.fn()],
  CameraView: () => null,
}));
jest.mock('expo/fetch', () => ({
  fetch: (input: string, init?: RequestInit) => globalThis.fetch(input, init),
}));

const HUB = 'https://box1.local:8443';
const BOX_CA = new TextEncoder().encode('box CA certificate stand-in');
const calls: string[] = [];
const realFetch = globalThis.fetch;
beforeEach(async () => {
  await forgetPin();
  mockCanAskAgain = true;
  calls.length = 0;
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push(`${init?.method ?? 'GET'} ${url}`);
    if (url === `${HUB}/v1/tls/ca.crt`) return new Response(BOX_CA, { status: 200 });
    if (url === `${HUB}/v1/fabric/phone-pairings/claim`) return new Response(null, { status: 204 });
    throw new TypeError('Unexpected request');
  }) as typeof fetch;
});

afterEach(() => {
  globalThis.fetch = realFetch;
});

async function renderConnect() {
  const save = jest.fn(async (_connection: Connection) => undefined);
  await render(
    <SessionProvider deps={{ load: async () => null, save, clear: async () => undefined, makeApi: () => v0Api() }}>
      <ConnectScreen />
    </SessionProvider>,
  );
  return save;
}

it.each([true, false])('pairs from pasted text when camera access is denied (can ask again: %s)', async (canAskAgain) => {
  mockCanAskAgain = canAskAgain;
  const code = canAskAgain ? 'PAST-0001-AAAA' : 'PAST-0002-AAAA';
  const text = `onemind-join:v2?hub=${encodeURIComponent(HUB)}&ca=${caSha256(BOX_CA)}&code=${code}&kind=phone`;
  const save = await renderConnect();
  await fireEvent.press(screen.getByTestId('scan-join'));
  await fireEvent.press(screen.getByRole('button', { name: 'Enter pairing text' }));
  await fireEvent.changeText(screen.getByLabelText('Pairing text'), ` ${text}\n`);
  await fireEvent.press(screen.getByRole('button', { name: 'Pair with this text' }));
  expect(await screen.findByTestId('join-short-code')).toHaveTextContent(code);
  expect(calls).toEqual([`GET ${HUB}/v1/tls/ca.crt`, `POST ${HUB}/v1/fabric/phone-pairings/claim`]);
  expect(await wasUsed(code)).toBe(true);
  expect(screen.getByText('Sign in with username and password')).toBeTruthy();
  expect(save).not.toHaveBeenCalled();
});

it('points a short matching code to the full pairing text without contacting the box', async () => {
  await renderConnect();
  await fireEvent.changeText(screen.getByTestId('join-code'), '7KQ4-M2XP-9D3F');
  await fireEvent.press(screen.getByTestId('use-join-code'));
  expect(await screen.findByText(/Open Pairing text in Pair your phone/)).toBeTruthy();
  expect(calls).toEqual([]);
});
