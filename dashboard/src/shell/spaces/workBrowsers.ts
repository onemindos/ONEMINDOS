// SPDX-License-Identifier: Apache-2.0
import { useHub } from '../../data/hub';
import { useSignedIn } from '../../session';

export const browserTab = (appId: string) => `browser-${appId}`;

export function useWorkBrowsers() {
  const { api, account, principal, mock } = useSignedIn();
  const { apps } = useHub();
  const who = account ?? principal;
  if (mock || !api.openBrowser || apps.error || who?.kind !== 'person') return [];
  // A role and catalog membership are enough for the owner. For adults, only
  // the shipped browsers have a known manifest policy (web.access defaults to adults).
  return (apps.data ?? []).filter(app => app.installed && app.browser && app.web_port
    // The app ID shares a 63-byte DNS label with "--" and a 16-byte profile key.
    && /^[a-z0-9][a-z0-9-]{0,44}$/.test(app.id)
    && (who.role === 'owner' || (who.role === 'adult' && !app.catalog_source && !app.custom_source
      && (app.id === 'firefox' || app.id === 'chromium'))));
}
