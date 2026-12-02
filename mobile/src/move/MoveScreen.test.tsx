// SPDX-License-Identifier: Apache-2.0
// Move to OneMind screen: the box's three numbers, honest reasons, no delete control, and passwords behind a fresh
// biometric check. The API here answers the shapes the box serves (core routers/move_in.py).
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { Action, MoveJob, MoveKindOption } from '../api/types';
import { MoveView, type MoveViewProps } from './MoveScreen';
import type { MoveDevice } from './native';

jest.mock('./native', () => ({ nativeMove: {} }));
jest.mock('../data', () => ({ useHubData: () => ({ refreshing: false, reload: async () => undefined, hubOffsetMs: 0 }), useNow: () => Date.now() }));
jest.mock('../lock/auth', () => ({ authenticate: jest.fn() }));
jest.mock('./readers', () => ({ ...jest.requireActual('./readers'), sealExport: jest.fn(async () => [{ alg: 'X25519-AES256GCM', epk: 'e', ct: 'c' }]) }));

const KINDS: MoveKindOption[] = [
  { kind: 'photos', lands_in: 'photos', paths: [{ path: 'phone', state: 'ready', reason: null },
    { path: 'file', state: 'coming', reason: 'Google Takeout, Apple and Microsoft archive readers are not built yet' }] },
  { kind: 'contacts', lands_in: 'contacts', paths: [{ path: 'phone', state: 'ready', reason: null }, { path: 'file', state: 'ready', reason: null }] },
  { kind: 'calendar', lands_in: 'calendar', paths: [{ path: 'phone', state: 'ready', reason: null }, { path: 'file', state: 'ready', reason: null }] },
  { kind: 'passwords', lands_in: 'vault', paths: [{ path: 'file', state: 'ready', reason: null }] },
];
const progress = (kind: 'contacts' | 'calendar' | 'passwords', n: Partial<MoveJob['kinds'][number]> = {}): MoveJob['kinds'][number] => ({
  kind, path: 'phone', found: 0, verified: 0, in_verified_backup: 0, failed: 0, problems: [], updated_at: '2026-12-02T18:00:00Z',
  cleanup: { locked: true, safe_to_remove: 0, reason: 'Nothing has been found at the source yet.' }, ...n,
});
const job = (kinds: MoveJob['kinds'] = [], banner: string | null = null): MoveJob => ({
  id: 'mj_1', trial: banner !== null, banner, created_at: '2026-12-02T18:00:00Z', updated_at: '2026-12-02T18:00:00Z',
  as_of: '2026-12-02T18:00:00Z', kinds,
});

async function setup(o: { job?: MoveJob; device?: Partial<MoveDevice>; auth?: boolean; photosSourceId?: string } = {}) {
  const api = {
    moveKinds: jest.fn(async () => KINDS),
    moveStart: jest.fn(async () => o.job ?? job()),
    moveJob: jest.fn(async () => o.job ?? job()),
    moveReportFound: jest.fn(async () => job()),
    moveImportItems: jest.fn(async (_id: string, body: { contacts?: unknown[] }) => job([progress('contacts', {
      found: 3, verified: body.contacts?.length ?? 0, failed: 1, cleanup: { locked: true, safe_to_remove: 0, reason: '2 of 3 are not in a verified backup yet.' },
      problems: [{ label: 'Feed store', problem: 'This contact has no name, phone number or email', note: null }],
    })])),
    moveImportFile: jest.fn(async () => job()),
    vaultImport: jest.fn(async () => ({ id: 'act_1', params: { count: 2 } }) as unknown as Action),
    secretsPublicKey: jest.fn(async () => ({ alg: 'X25519' as const, key: 'k', key_id: 'sk', sealed_alg: 'X25519-AES256GCM' as const })),
  };
  const discard = jest.fn();
  const device: MoveDevice = {
    contacts: jest.fn(async () => [{ id: '1', name: 'Ana Lee', phoneNumbers: [{ number: '+1 555 0100' }] }, { id: '2', company: 'Feed store' }, { name: 'no id' }]),
    events: jest.fn(async () => []),
    photoCount: jest.fn(async () => 12),
    pickFile: jest.fn(async () => ({ name: 'Chrome Passwords.csv', text: async () => 'name,url,username,password\n', discard })),
    timeZone: () => 'America/New_York',
    ...o.device,
  };
  const authenticate = jest.fn(async () => o.auth ?? true);
  const props: MoveViewProps = { api, device, authenticate, openPhotoBackup: jest.fn(), photosSourceId: o.photosSourceId };
  await render(<MoveView {...props} />);
  return { api, device, authenticate, discard, props };
}

it('shows each kind with its honest state and no control that deletes anything', async () => {
  await setup({ job: job([progress('contacts', { found: 4, verified: 3, in_verified_backup: 3, failed: 1,
    cleanup: { locked: true, safe_to_remove: 3, reason: '1 of 4 are not in a verified backup yet.' } })],
  'Trial box: what you bring stays in this trial.') });
  expect(await screen.findByText('Trial box: what you bring stays in this trial.')).toBeTruthy();
  expect(screen.getByLabelText('Contacts: 4 found, 3 on the box and verified, 3 in a verified backup, 1 could not come over.')).toBeTruthy();
  expect(screen.getByText('1 of 4 are not in a verified backup yet.')).toBeTruthy();
  expect(screen.getByText('Clean-up locked')).toBeTruthy();
  expect(screen.getByText(/From an export file: coming\. Google Takeout/)).toBeTruthy();
  const buttons = screen.getAllByRole('button');
  expect(buttons.length).toBeGreaterThan(0);
  const text = (n: unknown): string => typeof n === 'string' ? n
    : Array.isArray(n) ? n.map(text).join('') : n && typeof n === 'object' && 'children' in n ? text((n as { children: unknown }).children) : '';
  for (const b of buttons) expect(text(b)).not.toMatch(/delete|remove|clean up now/i);
  expect(buttons.map(text)).toContain('From this phone');
});

it('copies contacts from the phone with the phone\'s own count, and shows what could not come', async () => {
  const { api } = await setup();
  fireEvent.press(await screen.findByTestId('move-contacts-phone'));
  await waitFor(() => expect(api.moveImportItems).toHaveBeenCalledTimes(1));
  const [id, body] = api.moveImportItems.mock.calls[0]!;
  expect(id).toBe('mj_1');
  expect(body).toMatchObject({ kind: 'contacts', found: 3 });
  expect(body.contacts).toHaveLength(2); // the entry with no id is never sent
  expect(await screen.findByText('Feed store: This contact has no name, phone number or email')).toBeTruthy();
});

it('says so when the phone does not allow reading, and sends nothing', async () => {
  const { api } = await setup({ device: { contacts: jest.fn(async () => undefined) } });
  fireEvent.press(await screen.findByTestId('move-contacts-phone'));
  expect(await screen.findByText(/may not read your contacts/)).toBeTruthy();
  expect(api.moveImportItems).not.toHaveBeenCalled();
});

it('asks for Photo backup first, then reports the photo count with this phone\'s source', async () => {
  const first = await setup();
  fireEvent.press(await screen.findByTestId('move-photos-phone'));
  expect(await screen.findByText(/Turn on Photo backup first/)).toBeTruthy();
  expect(first.api.moveReportFound).not.toHaveBeenCalled();
  await screen.unmount();
  const { api } = await setup({ photosSourceId: 'src_01' });
  fireEvent.press(await screen.findByTestId('move-photos-phone'));
  await waitFor(() => expect(api.moveReportFound).toHaveBeenCalledWith('mj_1', { kind: 'photos', path: 'phone', found: 12, photos_source_id: 'src_01' }));
});

it('reads a password export only after a fresh biometric check, then files one request and drops its copy', async () => {
  const refused = await setup({ auth: false });
  fireEvent.press(await screen.findByTestId('move-passwords-file'));
  expect(await screen.findByText('Not confirmed, so nothing was read.')).toBeTruthy();
  expect(refused.device.pickFile).not.toHaveBeenCalled();
  await screen.unmount();
  const { api, discard } = await setup();
  fireEvent.press(await screen.findByTestId('move-passwords-file'));
  expect(await screen.findByText(/approve "Import 2 passwords" in Needs you/)).toBeTruthy();
  expect(api.vaultImport).toHaveBeenCalledWith(expect.objectContaining({ job_id: 'mj_1', sealed: [expect.objectContaining({ alg: 'X25519-AES256GCM' })] }));
  expect(discard).toHaveBeenCalled();
});

it('refuses a file of the wrong kind before reading it', async () => {
  const { api, discard } = await setup({ device: { pickFile: jest.fn(async () => ({ name: 'notes.txt', text: async () => 'x', discard: jest.fn() })) } });
  fireEvent.press((await screen.findAllByTestId('move-contacts-file'))[0]!);
  expect(await screen.findByText('Choose a .vcf file for contacts.')).toBeTruthy();
  expect(api.moveImportFile).not.toHaveBeenCalled();
  expect(discard).not.toHaveBeenCalled();
});
