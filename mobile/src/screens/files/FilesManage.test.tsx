// SPDX-License-Identifier: Apache-2.0
// Files > Manage and the per-file actions, against a fake gateway: every action files a request or says why it could
// not; a request is approved with the owner's password (D-046) over the shared challenge; parts hide without routes.
import { NavigationContainer } from '@react-navigation/native';
import { fireEvent, render, screen, within } from '@testing-library/react-native';
import { AccessibilityInfo } from 'react-native';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import type { ReactElement, ReactNode } from 'react';
import { Features, OP } from '../../api/client';
import { ApiError, type FileRequest } from '../../api/types';
import { HubDataProvider } from '../../data';
import { SessionProvider, useSession, type SessionDeps } from '../../session';
import type { Connection } from '../../storage';
import { v0Api } from '../../test/fakes';
import { setDeviceScheme } from '../../ui/theme';
import { tokens } from '../../ui/tokens.generated';
import { FilesScreen } from '../FilesScreen';
import { FilesManageScreen } from './FilesManageScreen';

beforeEach(() => jest.spyOn(AccessibilityInfo, 'isReduceMotionEnabled').mockResolvedValue(true));
afterEach(() => {
  setDeviceScheme('box');
  jest.restoreAllMocks();
});

const LIVE: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 't' };
const OWNER = {
  principal: { id: 'owner', kind: 'person' as const, role: 'owner' as const }, capabilities: ['can_approve', 'can_request'],
  token: null, session: { id: 'ses_1', expires_at: new Date(Date.now() + 3600_000).toISOString(), auth_method: 'password' }, passkeys: 0, totp: false,
};
const ALL = [OP.me, OP.approveOptions, OP.filesRoots, OP.filesStat, OP.filesPreview, OP.filesThumbnail, OP.filesOps, OP.filesTrash, OP.filesTrashEmpty, OP.filesShares, OP.filesShareCreate,
  OP.filesShareRevoke, OP.filesRequests, OP.filesRequestApprove, OP.filesGrants, OP.filesGrantRevoke, OP.filesHeldDownloads, OP.appPasswords];

function Gate({ children }: { children: ReactNode }) {
  const s = useSession().session;
  return s && s.features.source !== 'unknown' ? children : null;
}
async function mount(ui: ReactElement, over: Parameters<typeof v0Api>[0] = {}, ops: string[] = ALL) {
  const api = v0Api({ features: async () => new Features(ops, 'openapi'), me: async () => OWNER, actions: async () => [], ...over });
  const deps: SessionDeps = { load: async () => LIVE, save: async () => undefined, clear: async () => undefined, makeApi: () => api };
  await render(
    <SessionProvider deps={deps}>
      <Gate>
        <HubDataProvider intervalMs={0}>
          <NavigationContainer>{ui}</NavigationContainer>
        </HubDataProvider>
      </Gate>
    </SessionProvider>,
  );
  return api;
}

const REQ: FileRequest = { id: 'fr1', type: 'files.move', risk: 'sensitive', state: 'awaiting_approval', reason: null, plan_sha256: 'sha256:p', expires_at: new Date(Date.now() + 600_000).toISOString(),
  plan: { summary: 'Move taxes.pdf into Archive' }, requested_by: { id: 'agent1', kind: 'agent' }, deny_reason: null };

describe('Manage files', () => {
  it.each(['light', 'dark'] as const)('marks the active section, trash scope and password permissions in %s mode', async scheme => {
    setDeviceScheme(scheme);
    const roles = tokens[scheme];
    const filesTrash = jest.fn(async () => []);
    await mount(<FilesManageScreen />, {
      filesRequests: async () => [], filesShares: async () => [], filesTrash,
      filesHeldDownloads: async () => [], filesGrants: async () => [], appPasswords: async () => ({ app_passwords: [] }),
    });
    const sections = ['requests', 'shares', 'held', 'access', 'trash', 'passwords'];
    const selection = (id: string, selected: boolean) => {
      const item = screen.getByTestId(id);
      expect(item.props.accessibilityState.selected).toBe(selected);
      expect(item).toHaveStyle({
        borderWidth: selected ? 2 : 1,
        borderColor: selected ? roles.accent : roles['border-strong'],
        backgroundColor: selected ? roles['accent-soft'] : roles.surface,
      });
      expect(within(item).getByText(/\S/)).toHaveStyle({ color: roles.text });
    };
    for (const part of sections) {
      await fireEvent.press(screen.getByTestId(`manage-${part}`));
      for (const section of sections) selection(`manage-${section}`, section === part);
      if (part === 'trash') {
        selection('trash-home', true);
        selection('trash-shared', false);
        await fireEvent.press(screen.getByTestId('trash-shared'));
        selection('trash-home', false);
        selection('trash-shared', true);
        expect(filesTrash).toHaveBeenLastCalledWith('shared');
      }
      if (part === 'passwords') {
        for (const scope of ['home', 'shared']) {
          for (const grant of ['none', 'r', 'rw']) {
            await fireEvent.press(screen.getByTestId(`apw-${scope}-${grant}`));
            for (const option of ['none', 'r', 'rw']) selection(`apw-${scope}-${option}`, option === grant);
          }
        }
      }
    }
  });

  it('hides the parts the hub does not serve', async () => {
    await mount(<FilesManageScreen />, { filesRequests: async () => [] }, [OP.me, OP.filesRequests]);
    expect(await screen.findByTestId('manage-requests')).toBeTruthy();
    expect(screen.queryByTestId('manage-trash')).toBeNull();
    expect(screen.queryByTestId('manage-passwords')).toBeNull();
  });

  it('approves a file request with the password over the shared challenge (D-046)', async () => {
    const approveOptions = jest.fn(async () => ({ challenge: 'pw-ch', plan_sha256: 'sha256:p', action_sha256: 'sha256:a', expires_at: REQ.expires_at, password_available: true }));
    const filesRequestApprove = jest.fn(async () => ({ ...REQ, state: 'succeeded' }));
    await mount(<FilesManageScreen />, { filesRequests: async () => [REQ], approveOptions, filesRequestApprove });
    expect(await screen.findByText('Move taxes.pdf into Archive')).toBeTruthy();
    expect(screen.getByTestId('request-approve-fr1')).toBeDisabled();
    await fireEvent.changeText(screen.getByTestId('request-password'), 'a test passphrase');
    await fireEvent.press(screen.getByTestId('request-approve-fr1'));
    expect(await screen.findByText(/Approved/)).toBeTruthy();
    expect(approveOptions).toHaveBeenCalledWith('fr1', { method: 'password' });
    expect(filesRequestApprove).toHaveBeenCalledWith('fr1', expect.objectContaining({ password: { challenge: 'pw-ch', password: 'a test passphrase' } }));
  });

  it('refuses a request without a password and says when the password is wrong', async () => {
    const filesRequestDeny = jest.fn(async () => ({ ...REQ, state: 'denied' }));
    const approveOptions = jest.fn(async () => ({ challenge: 'c', plan_sha256: 'sha256:p', action_sha256: 'sha256:a', expires_at: REQ.expires_at, password_available: true }));
    const filesRequestApprove = jest.fn().mockRejectedValueOnce(new ApiError(401, 'unauthenticated', 'no', { reason: 'bad_credentials' }));
    await mount(<FilesManageScreen />, { filesRequests: async () => [REQ], filesRequestDeny, approveOptions, filesRequestApprove });
    await fireEvent.changeText(await screen.findByTestId('request-password'), 'nope');
    await fireEvent.press(screen.getByTestId('request-approve-fr1'));
    expect(await screen.findByText(/That password is not right/)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('request-deny-fr1'));
    expect(await screen.findByText(/Denied/)).toBeTruthy();
    expect(filesRequestDeny).toHaveBeenCalledTimes(1);
  });

  it('lets the requester cancel their own request', async () => {
    const mine = { ...REQ, requested_by: { id: 'owner', kind: 'person' } };
    const filesRequestCancel = jest.fn(async () => ({ ...mine, state: 'cancelled' }));
    await mount(<FilesManageScreen />, { filesRequests: async () => [mine], filesRequestCancel });
    await fireEvent.press(await screen.findByTestId('request-cancel-fr1'));
    expect(await screen.findByText('Request cancelled. Nothing changed.')).toBeTruthy();
    expect(filesRequestCancel).toHaveBeenCalledWith('fr1');
  });

  it('puts an item back from the trash and asks before emptying it', async () => {
    const item = { id: 't1', trash: 'home' as const, root: 'home:owner', path: '/old.txt', name: 'old.txt', type: 'file', size: 10, trashed_at: new Date().toISOString(), purge_at: new Date(Date.now() + 86400_000).toISOString() };
    const filesOp = jest.fn(async () => ({}));
    const filesTrashEmpty = jest.fn(async () => ({ state: 'awaiting_approval' }));
    await mount(<FilesManageScreen initial="trash" />, { filesTrash: async () => [item], filesOp, filesTrashEmpty });
    await fireEvent.press(await screen.findByTestId('trash-restore-t1'));
    expect(filesOp).toHaveBeenCalledWith({ op: 'restore_trash', trash_id: 't1' });
    await fireEvent.press(screen.getByTestId('trash-empty'));
    await fireEvent.press(screen.getByTestId('trash-empty-confirm'));
    expect(await screen.findByText(/Nothing is deleted until an owner approves/)).toBeTruthy();
    expect(filesTrashEmpty).toHaveBeenCalledWith('home', expect.any(String));
  });

  it('lists share links and stops one', async () => {
    const link = { id: 's1', name: 'Taxes', created_by: 'owner', state: 'active', items: [{ kind: 'file', root: 'home:owner', path: '/taxes.pdf' }], password: false, created_at: new Date().toISOString(), expires_at: new Date(Date.now() + 86400_000).toISOString(), opened_count: 2 };
    const filesShareRevoke = jest.fn(async () => ({}));
    await mount(<FilesManageScreen initial="shares" />, { filesShares: async () => [link], filesShareRevoke });
    expect(await screen.findByText('Taxes')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('share-revoke-s1'));
    expect(await screen.findByText('The link is stopped.')).toBeTruthy();
    expect(filesShareRevoke).toHaveBeenCalledWith('s1');
  });

  it('releases and deletes a held download', async () => {
    const held = { id: 'h1', name: 'setup.exe', reason: 'executable', received_at: new Date().toISOString(), sha256: 'x', size: 5000, state: 'held', verdict: 'executable' };
    const filesDownloadRelease = jest.fn(async () => ({ state: 'awaiting_approval' }));
    const filesDownloadDiscard = jest.fn(async () => undefined);
    await mount(<FilesManageScreen initial="held" />, { filesHeldDownloads: async () => [held], filesDownloadRelease, filesDownloadDiscard });
    expect(await screen.findByText('It is a program')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('held-release-h1'));
    expect(await screen.findByText(/moves into Files when an owner approves/)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('held-discard-h1'));
    expect(await screen.findByText('setup.exe was deleted.')).toBeTruthy();
  });

  it('takes access back', async () => {
    const grant = { id: 'g1', subject: { kind: 'app', id: 'a' }, slot: null, root: 'home:owner', path: '/Photos', access: 'r', revoked_at: null };
    const filesGrantRevoke = jest.fn(async () => ({}));
    await mount(<FilesManageScreen initial="access" />, { filesGrants: async () => [grant], filesGrantRevoke });
    await fireEvent.press(await screen.findByTestId('grant-revoke-g1'));
    expect(await screen.findByText('Access taken back.')).toBeTruthy();
    expect(filesGrantRevoke).toHaveBeenCalledWith('g1');
  });

  it('makes an app password shown once, and stops one', async () => {
    const appPasswords = jest.fn(async () => ({ app_passwords: [{ id: 'p1', person_id: 'owner', label: 'Old Mac', scopes: ['home:rw'], created_at: new Date().toISOString(), last_used_at: null }] }));
    const appPasswordCreate = jest.fn(async () => ({ username: 'zeus', password: 'one-time-secret' }));
    const appPasswordRevoke = jest.fn(async () => undefined);
    await mount(<FilesManageScreen initial="passwords" />, { appPasswords, appPasswordCreate, appPasswordRevoke });
    expect(await screen.findByText('Old Mac')).toBeTruthy();
    await fireEvent.changeText(screen.getByTestId('app-password-label'), 'MacBook');
    await fireEvent.press(screen.getByTestId('app-password-make'));
    expect(await screen.findByTestId('app-password-made')).toHaveTextContent(/one-time-secret.*shown once/);
    expect(appPasswordCreate).toHaveBeenCalledWith({ label: 'MacBook', scopes: ['home:rw', 'shared:r'] });
    await fireEvent.press(screen.getByTestId('app-password-revoke-p1'));
    expect(appPasswordRevoke).toHaveBeenCalledWith('p1');
  });
});

describe('Files actions', () => {
  const HOME = { root: 'home:owner', kind: 'home', name: 'My files', path: '/', writable: true, used_bytes: 1, quota_bytes: null };
  const FILES = async () => [{ name: 'a.txt', type: 'file' as const, size: 12 }];
  async function open(over: Parameters<typeof v0Api>[0] = {}) {
    const api = await mount(<FilesScreen device={{ pick: jest.fn(), download: jest.fn(), share: jest.fn() } as never} />, { filesRoots: async () => [HOME], filesList: FILES, ...over });
    await fireEvent.press(await screen.findByTestId('root-home:owner'));
    await screen.findByTestId('file-a.txt');
    return api;
  }

  it('shows Manage files on the root when the hub serves any part', async () => {
    const Stack = createNativeStackNavigator();
    await mount(<Stack.Navigator><Stack.Screen name="Files" component={FilesScreen} /><Stack.Screen name="FilesManage" component={FilesManageScreen} /></Stack.Navigator>, { filesRoots: async () => [HOME], filesRequests: async () => [] });
    await fireEvent.press(await screen.findByTestId('files-manage'));
    expect(await screen.findByTestId('files-manage-screen')).toBeTruthy();
  });

  it('reads the details of a file', async () => {
    const filesStat = jest.fn(async () => ({ root: 'home:owner', path: '/a.txt', name: 'a.txt', type: 'file', size: 12, mtime: new Date().toISOString() }));
    const filesPreview = jest.fn(async () => ({ mime: 'text/plain', kind: 'text', size: 12, inline_safe: true, text: { excerpt: 'hello there', truncated: false } }));
    await open({ filesStat, filesPreview });
    await fireEvent.press(screen.getByTestId('details-a.txt'));
    expect(await screen.findByText('hello there')).toBeTruthy();
    expect(filesStat).toHaveBeenCalledWith('home:owner', '/a.txt');
  });

  it('renames and deletes, and says when an owner must approve', async () => {
    const filesOp = jest.fn(async () => ({ state: 'awaiting_approval' }));
    await open({ filesOp });
    await fireEvent.press(screen.getByTestId('rename-a.txt'));
    await fireEvent.changeText(screen.getByTestId('rename-input-a.txt'), 'b.txt');
    await fireEvent.press(screen.getByTestId('rename-save-a.txt'));
    expect(await screen.findByText(/Renamed to b.txt.*waits for an owner/)).toBeTruthy();
    expect(filesOp).toHaveBeenCalledWith({ op: 'rename', root: 'home:owner', path: '/a.txt', name: 'b.txt' });
    await fireEvent.press(screen.getByTestId('delete-a.txt'));
    await fireEvent.press(screen.getByTestId('delete-confirm-a.txt'));
    expect(filesOp).toHaveBeenLastCalledWith({ op: 'trash', root: 'home:owner', path: '/a.txt' });
  });

  it('makes a share link and shows the address once', async () => {
    const filesShareCreate = jest.fn(async () => ({ id: 's', state: 'awaiting_approval', one_time: { token: 't', path: '/s/t', url: 'https://hub.example/s/t' } }));
    await open({ filesShareCreate });
    await fireEvent.press(screen.getByTestId('share-a.txt'));
    await fireEvent.press(screen.getByTestId('share-make-a.txt'));
    expect(await screen.findByTestId('share-url-a.txt')).toHaveTextContent(/https:\/\/hub\.example\/s\/t/);
    expect(filesShareCreate).toHaveBeenCalledWith(expect.objectContaining({ items: [{ kind: 'file', root: 'home:owner', path: '/a.txt' }] }));
  });

  it('makes a folder', async () => {
    const filesOp = jest.fn(async () => ({}));
    await open({ filesOp });
    await fireEvent.changeText(screen.getByTestId('new-folder-name'), 'Taxes');
    await fireEvent.press(screen.getByTestId('new-folder-make'));
    expect(await screen.findByText('Taxes was made.')).toBeTruthy();
    expect(filesOp).toHaveBeenCalledWith({ op: 'mkdir', root: 'home:owner', path: '/Taxes' });
  });

  it('says plainly when a hub refuses a change', async () => {
    const filesOp = jest.fn().mockRejectedValue(new ApiError(403, 'permission_denied', 'no'));
    await open({ filesOp });
    await fireEvent.press(screen.getByTestId('delete-a.txt'));
    await fireEvent.press(screen.getByTestId('delete-confirm-a.txt'));
    expect(await screen.findByText(/may not do deleting/)).toBeTruthy();
  });
});
