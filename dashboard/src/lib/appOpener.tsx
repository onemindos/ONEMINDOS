// SPDX-License-Identifier: Apache-2.0
// One way to open an installed app, for every list and button (WO-115). appOpening (data/adapters.ts) decides where an
// app opens from this page's address; this carries it out: a new tab, a window, the app's own page in OneMind, or a
// message with the reason and a link to the address where the app does open.
import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router';
import { Button, Dialog, useToast } from '@onemind/ui';
import type { components } from '@onemind/sdk';
import { appOpening, boxAddress, type AppOpening, type BoxAddress, type OpenableApp } from '../data/adapters';
import { useSignedIn } from '../session';
import { href } from '../shell/routes';
import { useGateway, viaSdk } from './gateway';
import { usePoll } from './hooks';
import { openApp, openScreenApp } from './openApp';

export const REACH_BOX_PATH = '/help/box-name';

interface OpenApp {
  /** What "Open" does for this app from this page. */
  opening: (app: OpenableApp) => AppOpening;
  /** Do it. */
  open: (app: OpenableApp) => void;
  /** The box's own name, once the hub has said it. Asked for only on a page served under another address. */
  box: BoxAddress | undefined;
}

const Ctx = createContext<OpenApp>({
  opening: (app) => appOpening(app),
  open: () => { throw new Error('useOpenApp outside OpenAppProvider'); },
  box: undefined,
});

export const useOpenApp = () => useContext(Ctx);

export function OpenAppProvider({ children }: { children: ReactNode }) {
  const { api, token, mock } = useSignedIn();
  const gateway = useGateway(token);
  const navigate = useNavigate();
  const toast = useToast();
  const host = window.location.hostname.toLowerCase();
  const named = host === 'localhost' || host.endsWith('.local');
  // Asked again now and then: the owner may rename the box while this page is open.
  const address = usePoll(async () => (named || !api.instanceAddress ? undefined : api.instanceAddress()), named ? 0 : 60_000);
  const box = useMemo(() => boxAddress(address.data), [address.data]);
  const [asked, setAsked] = useState<OpenableApp>();

  // On the box's own screen an app gets a window of its own, so it needs a desktop that can bring OneMind back to the
  // front. A wall screen (kiosk) has no window manager. The address does not tell the two apart (both carry kiosk=1);
  // the hub does: only a running desktop offers programs. Until it has said so, the answer stays "not on this screen".
  const local = !token && !mock && window.location.origin === 'http://localhost:8080';
  const desktop = usePoll(async () => local && ((await viaSdk(() => gateway.call<components['schemas']['BoxScreen'] | undefined>(
    { method: 'GET', path: '/v1/instance/screen' })))?.programs?.length ?? 0) > 0, local ? 15_000 : 0);
  const onScreen = local && desktop.data === true;
  const opening = useCallback((app: OpenableApp): AppOpening => {
    const result = appOpening(app, box);
    return onScreen && result.kind === 'own-screen' ? { kind: 'here', url: `http://${app.id}.localhost:8080/` } : result;
  }, [box, onScreen]);
  const open = useCallback((app: OpenableApp) => {
    const o = opening(app);
    if (o.kind === 'here') {
      (onScreen ? openScreenApp(app.id, app.name || app.id) : openApp(api, o.url)).catch((e: unknown) => toast.show({
        tone: 'bad', title: `OneMind could not open ${app.name || app.id}`, body: e instanceof Error ? e.message : 'The sign-in for this app failed.',
      }));
    } else if (o.kind === 'window') navigate(o.path);
    else if (o.kind === 'elsewhere' || o.kind === 'own-screen') setAsked(app);
    else navigate(href.manage(app.id));
  }, [api, opening, onScreen, navigate, toast]);

  const value = useMemo(() => ({ opening, open, box }), [opening, open, box]);
  return <Ctx.Provider value={value}>
    {children}
    {asked && <NotFromHere app={asked} opening={opening(asked)} onClose={() => setAsked(undefined)} />}
  </Ctx.Provider>;
}

function NotFromHere({ app, opening, onClose }: { app: OpenableApp; opening: AppOpening; onClose: () => void }) {
  const go = useRef<HTMLAnchorElement>(null);
  if (!('reason' in opening)) return null;
  const elsewhere = opening.kind === 'elsewhere';
  return <Dialog open size="sm" onClose={onClose} initialFocus={go} description={opening.reason}
    title={`${app.name || app.id} ${elsewhere ? 'opens at another address' : 'does not open here'}`}
    actions={<Button onClick={onClose}>Close</Button>}>
    {elsewhere && <OpenElsewhere opening={opening} link={go} onLeave={onClose} />}
  </Dialog>;
}

/** The link to where the app opens, and what to do when this device does not find that name. */
export function OpenElsewhere({ opening, link, onLeave }: { opening: Extract<AppOpening, { kind: 'elsewhere' }>; link?: React.Ref<HTMLAnchorElement>; onLeave?: () => void }) {
  return <>
    {opening.url && <p><a ref={link} className="om-btn om-btn-primary dash-open-elsewhere" href={opening.url}>Open OneMind at {opening.host}</a></p>}
    <p className="om-hint">Does that address not open on this device? <Link to={REACH_BOX_PATH} onClick={onLeave}>How to reach your box by its name</Link></p>
  </>;
}

/** The short reason on a card; a screen reader hears the whole sentence with the button that points here. */
export function OpenNote({ id, opening }: { id: string; opening: AppOpening }) {
  if (!('reason' in opening)) return null;
  return <small id={id} className="om-hint"><span aria-hidden="true">{opening.label}</span><span className="om-visually-hidden">{opening.reason}</span></small>;
}
