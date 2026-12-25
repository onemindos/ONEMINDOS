// SPDX-License-Identifier: Apache-2.0
// One way to open an installed app, for every list and button (WO-115). appOpening (data/adapters.ts) decides where an
// app opens from this page's address; this carries it out: a new tab, a window, the app's own page in OneMind, or a
// message with the reason and a link to the address where the app does open.
import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router';
import { Button, Dialog, useToast } from '@onemind/ui';
import { appOpening, boxAddress, type AppOpening, type BoxAddress, type OpenableApp } from '../data/adapters';
import { useSignedIn } from '../session';
import { href } from '../shell/routes';
import { usePoll } from './hooks';
import { openApp } from './openApp';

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
  const { api } = useSignedIn();
  const navigate = useNavigate();
  const toast = useToast();
  const host = window.location.hostname.toLowerCase();
  const named = host === 'localhost' || host.endsWith('.local');
  // Asked again now and then: the owner may rename the box while this page is open.
  const address = usePoll(async () => (named || !api.instanceAddress ? undefined : api.instanceAddress()), named ? 0 : 60_000);
  const box = useMemo(() => boxAddress(address.data), [address.data]);
  const [asked, setAsked] = useState<OpenableApp>();

  const opening = useCallback((app: OpenableApp) => appOpening(app, box), [box]);
  const open = useCallback((app: OpenableApp) => {
    const o = appOpening(app, box);
    if (o.kind === 'here') {
      openApp(api, o.url).catch((e: unknown) => toast.show({
        tone: 'bad', title: `OneMind could not open ${app.name || app.id}`, body: e instanceof Error ? e.message : 'The sign-in for this app failed.',
      }));
    } else if (o.kind === 'window') navigate(o.path);
    else if (o.kind === 'elsewhere' || o.kind === 'own-screen') setAsked(app);
    else navigate(href.manage(app.id));
  }, [api, box, navigate, toast]);

  const value = useMemo(() => ({ opening, open, box }), [opening, open, box]);
  return <Ctx.Provider value={value}>
    {children}
    {asked && <NotFromHere app={asked} opening={appOpening(asked, box)} onClose={() => setAsked(undefined)} />}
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
