// SPDX-License-Identifier: Apache-2.0
import type { CatalogApp as StoreApp } from '@onemind/ui';
import type { CatalogApp } from '../../api/types';

export function marketAppKind(app: Pick<CatalogApp, 'id' | 'custom_source'>, systemIds: ReadonlySet<string> | undefined): StoreApp['app_kind'] {
  if (app.custom_source) return 'Your own';
  if (systemIds?.has(app.id)) return 'OneMind';
  // /v1/apps lists deployable on-box apps. Native apps are in /v1/system-apps.
  // TODO(spaces): Use the Cloud label once the gateway lists cloud connectors.
  return systemIds ? 'Self-hosted' : undefined;
}
