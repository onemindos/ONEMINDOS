// SPDX-License-Identifier: Apache-2.0
import type { CatalogApp } from '../api/types';
import { hitTarget, parseAppCommand } from './commands';

const app = (over: Partial<CatalogApp>) => ({ id: 'jellyfin', name: 'Jellyfin', installed: true, status: 'running', ...over }) as CatalogApp;

describe('command sheet logic', () => {
  it('reads a stop command for a running app by name or id', () => {
    expect(parseAppCommand('stop Jellyfin', [app({})])).toMatchObject({ type: 'app.stop', app: { id: 'jellyfin' } });
    expect(parseAppCommand('Restart  jellyfin', [app({})])?.type).toBe('app.restart');
  });
  it('does not offer a change the box would refuse right now', () => {
    expect(parseAppCommand('start jellyfin', [app({})])).toBeUndefined();
    expect(parseAppCommand('stop jellyfin', [app({ status: 'stopping' })])).toBeUndefined();
    expect(parseAppCommand('stop jellyfin', [app({ installed: false })])).toBeUndefined();
    expect(parseAppCommand('stop nothing', [app({})])).toBeUndefined();
  });
  it('opens the hits the phone has a screen for and flags the rest', () => {
    expect(hitTarget({ link: 'onemind://app/tips/first-backup' })).toEqual({ screen: 'Tips', params: { id: 'first-backup' } });
    expect(hitTarget({ link: 'onemind://app/files/open?root=shared&path=%2Fa' })).toEqual({ screen: 'Files' });
    expect(hitTarget({ link: 'onemind://app/settings/notes/sync' })).toEqual({ screen: 'BuiltinApp', params: { id: 'notes' } });
    expect(hitTarget({ link: 'https://example.com' })).toBeUndefined();
  });
});
