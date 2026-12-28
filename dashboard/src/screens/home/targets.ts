// SPDX-License-Identifier: Apache-2.0
import { SETTINGS_SECTIONS } from '@onemind/ui';
import { fileLocation, type FileLocation } from '../../files/location';
import { mayOpen, placeOf } from '../../pages/fabric/app/parts';
import { PRO_SETTINGS } from '../../shell/proSettings';
import { showsNav, type View } from '../../shell/roles';
import { routeFor } from '../../shell/wm/ScreenRoutes';
import { SETTINGS_PAGES } from '../registry';
import { contentKind } from './pageContent';

export type HomeTarget =
  | { kind: 'app' | 'screen' | 'settings' | 'note' | 'machine'; id: string }
  | { kind: 'file'; location: FileLocation };

const ID = /^[a-z0-9][a-z0-9-]{0,62}$/;
const NOTE = /^[a-z0-9-]{1,80}$/i;
const MACHINE = /^(node|hub|vm):[a-zA-Z0-9._-]{1,128}$/;

export function settingsTarget(id: string, view: View, role?: string | null) {
  const section = SETTINGS_SECTIONS.find(item => item.id === id);
  const page = SETTINGS_PAGES.get(id);
  if (!section || !page || view === 'unknown' || (view !== 'pro' && PRO_SETTINGS.has(section.id))) return;
  if (section.id === 'care' && role !== 'owner') return;
  const path = page.to ?? `/settings/${id}`;
  const route = routeFor(path);
  if (!route || (route.owner && role !== 'owner') || !showsNav(route.screen.id, view, role)) return;
  return { label: section.label, path };
}

export function targetCardId(target: HomeTarget, builtin = false): string | undefined {
  if (target.kind === 'file') {
    const { root, path } = target.location;
    const params = new URLSearchParams({ root, path });
    return fileLocation(params) ? `file:${params}` : undefined;
  }
  const { kind, id } = target;
  if (kind === 'note') return NOTE.test(id) ? `note:${id}` : undefined;
  if (kind === 'machine') return MACHINE.test(id) ? `machine:${id}` : undefined;
  if (!ID.test(id) || id === 'home' || id === 'spaces') return;
  if (kind === 'screen') return id.length <= 40 ? `sys:${id}` : undefined;
  if (kind === 'settings') return `settings:${id}`;
  if (builtin && (id === 'notes' || id === 'calendar')) return `sys:${id}`;
  return `${builtin ? 'builtin' : 'app'}:${id}`;
}

export function localOnly(card: string): boolean {
  return !!contentKind(card) || /^(file|note|machine|settings|builtin):/.test(card);
}

export function localTargetValid(card: string): boolean {
  const offset = card.indexOf(':');
  const kind = card.slice(0, offset);
  const id = card.slice(offset + 1);
  if (contentKind(card)) return NOTE.test(id);
  if (kind === 'file') return !!fileLocation(new URLSearchParams(id));
  if (kind === 'note') return NOTE.test(id);
  if (kind === 'machine') return MACHINE.test(id);
  if (kind === 'settings' || kind === 'builtin') return ID.test(id);
  return /^(sys|app|node|link):[a-zA-Z0-9._-]{1,64}$/.test(card);
}

export function windowTarget(path: string, view: View, role?: string | null): HomeTarget | undefined {
  if (!path.startsWith('/') || !URL.canParse(path, 'http://localhost')) return;
  const url = new URL(path, 'http://localhost');
  if (url.origin !== 'http://localhost') return;
  const { pathname, searchParams } = url;
  const route = routeFor(pathname);
  if (!route || ((route.owner || ['terminal', 'troubleshoot'].includes(route.screen.id)) && role !== 'owner')
    || !showsNav(route.screen.id, view, role)) return;
  if (route.section && route.screen.id === 'settings') {
    return settingsTarget(route.section, view, role) ? { kind: 'settings', id: route.section } : undefined;
  }
  if (route.screen.id === 'files') {
    const location = fileLocation(searchParams);
    if (location) return { kind: 'file', location };
  }
  if (route.window === 'fabric') {
    const { part, thing } = placeOf(pathname);
    if (!mayOpen(part, view, role)) return;
    if (thing && MACHINE.test(thing)) return { kind: 'machine', id: thing };
  }
  const note = /^\/apps\/notes\/records\/([a-z0-9-]+)$/i.exec(pathname)?.[1];
  if (note) return { kind: 'note', id: note };
  const app = route.params.appId ?? /^\/(?:market|installed|browser)\/([a-z0-9-]+)$/.exec(pathname)?.[1];
  if (app && route.screen.id !== 'settings') return { kind: 'app', id: app };
  const { id } = route.screen;
  return id !== 'home' && id !== 'spaces' && id !== 'stop' && !route.screen.partOf && !route.screen.path.includes(':')
    ? { kind: 'screen', id } : undefined;
}
