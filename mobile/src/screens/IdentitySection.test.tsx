// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react-native';
import type { Me } from '../api/types';
import type { LiveConnection } from '../storage';
import { IdentitySection } from './IdentitySection';

const principal = { id: 'owner', kind: 'person', role: 'owner' };
const mockSession = {
  principal,
  me: { principal, passkeys: 0, session: null as Me['session'] },
  connection: { hubUrl: 'https://box.example', auth: 'passkey' as LiveConnection['auth'] },
  canDecide: 'yes',
  features: { has: () => false },
};

jest.mock('../session', () => ({ useSignedIn: () => mockSession }));
jest.mock('../lib/passkeys', () => ({ platformPasskeys: () => undefined }));

it.each([
  ['password', 'Password'],
  ['password+totp', 'Password and authenticator'],
  ['passkey', 'Passkey'],
  ['enrolment', 'Enrolment code'],
  ['older-method', 'OneMind session'],
  [undefined, 'OneMind session'],
])('uses the reported sign-in method %s for a renewable session', async (method, label) => {
  mockSession.connection.auth = 'passkey';
  mockSession.me.session = { id: 'session', expires_at: '2026-12-10T01:00:00Z', auth_method: method };
  await render(<IdentitySection phone={undefined} />);
  expect(screen.getByText(label)).toBeTruthy();
});

it('describes a renewable session neutrally while identity is loading', async () => {
  mockSession.connection.auth = 'passkey';
  mockSession.me.session = null;
  await render(<IdentitySection phone={undefined} />);
  expect(screen.getByText('OneMind session')).toBeTruthy();
});

it('recognizes an access-token connection', async () => {
  mockSession.connection.auth = undefined;
  mockSession.me.session = null;
  await render(<IdentitySection phone={undefined} />);
  expect(screen.getByText('Access token')).toBeTruthy();
});
