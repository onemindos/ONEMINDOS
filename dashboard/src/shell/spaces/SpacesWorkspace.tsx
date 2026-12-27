// SPDX-License-Identifier: Apache-2.0
import { APPEARANCE_WALLPAPERS, APPEARANCE_WALLPAPER_IDS, Button, Dialog, StateView, wallpaperBackground, wallpaperMinDim } from '@onemind/ui';
import { uuid4, type components } from '@onemind/sdk';
import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react';
import { createPortal } from 'react-dom';
import { Link, useLocation, useNavigate } from 'react-router';
import { useGateway } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { routeFor, ScreenRoutes } from '../wm/ScreenRoutes';
import { addPanel, DESKTOP_ID, editSpace, focusPanelTab, layoutSpace, MAX_SPACES, panelPlacement, selectSpace, type Layout, type Space } from './model';
import { Panels } from './Panels';
import { ChoosePanel } from './ChoosePanel';
import { PlainDesktop } from './PlainDesktop';
import { useSpacesController } from './SpacesController';
import { EditSpace } from './EditSpace';
import { Group, Row } from '../bar/parts';
import { useSavedLayouts, type LayoutWindows } from './SavedLayouts';
import { shownSpaces, spaceIcon } from './shownSpaces';
import { SpaceMenu } from './SpaceMenu';
import { NewSpacePicker } from './SpaceKits';
import { LayoutPreview } from './SpaceAppearance';
import { useDisplayTargets } from './displayTargets';
import './spaces.css';

type Site = components['schemas']['GeoSite'];
const newSpace = (name: string, place_id: string | null = null): Space => ({
  id: uuid4(), name, place_id, kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default',
  slots: place_id ? [{ tabs: ['map'], active_tab: 0 }] : [],
});

/** Where the parts of a Space that must work while an app is in front are drawn, outside the inert page. */
export interface SpaceSlots {
  /** In the menu bar: the Space's name and its menu. */
  menuSlot: HTMLElement | null;
  /** Under the menu bar: what a person must see without opening the menu. */
  messageSlot: HTMLElement | null;
}

const windowWord = (n: number) => n ? `${n} ${n === 1 ? 'window' : 'windows'}` : undefined;

export function SpacesWorkspace({ captureWindows, restoreWindows, windowsIn, hasWindows, menuSlot, messageSlot }: {
  hasWindows: boolean;
  /** How many windows are open in a Space, also in one that is not shown now. */
  windowsIn: (spaceId: string) => number;
} & LayoutWindows & SpaceSlots) {
  const { token, mock } = useSignedIn();
  const client = useGateway(token);
  const store = useSpacesController();
  const displays = useDisplayTargets();
  const sites = usePoll(() => mock ? Promise.resolve([]) : client.call<Site[]>({ method: 'GET', path: '/v1/sites' }), 60_000);
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  const options = new URLSearchParams(pathname === '/' || pathname === '/spaces' ? search : '');
  const place = options.get('place');
  const show = options.get('show');
  const chooser = options.get('chooser');
  const target = sites.data?.find(site => site.id === place);
  const [choosing, setChoosing] = useState(false);
  const [creating, setCreating] = useState(false);
  const [customize, setCustomize] = useState(false);
  const [picker, setPicker] = useState<number | null>(null);
  const [focusedPanel, setFocusedPanel] = useState<{ spaceId: string; slot: number; tab: number }>();
  const focusHandled = useCallback(() => setFocusedPanel(undefined), []);
  const [issue, setIssue] = useState('');
  const nameButton = useRef<HTMLButtonElement>(null);
  const takeFocus = useRef(false);
  const { doc, update } = store;
  const space = doc?.spaces.find(s => s.id === doc.active_space_id);
  const shown = doc ? shownSpaces(doc) : [];
  const change = useCallback((next: Space) => update(current => editSpace(current, next)), [update]);
  const applyLayout = useSavedLayouts(space, change, restoreWindows);
  const choice = APPEARANCE_WALLPAPER_IDS.find(id => id === space?.wallpaper);

  useEffect(() => {
    if (!doc) return;
    if (chooser) { setChoosing(true); navigate('/', { replace: true }); }
    else if (show) {
      update(current => selectSpace(current, show));
      navigate('/', { replace: true });
    }
  }, [chooser, doc, navigate, show, update]);

  useEffect(() => {
    if (!place || !doc || (!sites.data && !sites.error)) return;
    if (sites.error || !target) {
      setIssue(sites.error ? 'Could not read this place from the hub.' : 'This place is no longer available on the hub.');
      navigate('/', { replace: true });
      return;
    }
    const match = doc.spaces.find(s => s.place_id === target.id);
    if (!match && doc.spaces.length >= MAX_SPACES) { setIssue('Delete a space before making one for this place.'); }
    else {
      setIssue('');
      const next = match ?? newSpace(target.name, target.id);
      update(current => {
        const existing = current.spaces.find(item => item.place_id === target.id);
        if (existing) return selectSpace(current, existing.id);
        if (current.spaces.length >= MAX_SPACES) return current;
        return { ...current, active_space_id: next.id, spaces: [...current.spaces, next] };
      });
    }
    navigate('/', { replace: true });
  }, [doc, navigate, place, sites.data, sites.error, target, update]);

  useEffect(() => {
    if (!doc) return;
    function onKey(event: KeyboardEvent) {
      if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.defaultPrevented || document.querySelector('[aria-modal=true]')) return;
      if ((event.target as HTMLElement | null)?.closest('input, textarea, select, [contenteditable]')) return;
      const match = /^Digit(\d)$/.exec(event.code);
      const target = match && doc ? shownSpaces(doc)[Number(match[1])] : undefined;
      if (!target) return;
      event.preventDefault();
      event.stopPropagation();
      update(current => selectSpace(current, target.id));
      navigate('/');
    }
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [doc, navigate, update]);

  if (mock) return <p role="status">Spaces are not connected yet. Connect to your hub to open saved spaces.</p>;
  if (!doc || !space) return store.error
    // Under the bar, not on this page: a reload can fail while an app is in front, and then this page is inert.
    ? messageSlot && createPortal(<aside className="spaces-messages" aria-label="Space messages">
      <p role="alert">Could not open Spaces. {store.error} <Button size="sm" variant="secondary" onClick={reload}>Try again</Button></p>
    </aside>, messageSlot)
    : <StateView state="loading" what="Your spaces" />;

  function switchTo(id: string) {
    update(current => selectSpace(current, id));
    setChoosing(false);
  }
  function openNewSpace() {
    setChoosing(false);
    setCreating(true);
  }
  function append(next: Space) {
    update(current => current.spaces.length >= MAX_SPACES ? current
      : { ...current, active_space_id: next.id, spaces: [...current.spaces, next] });
    setChoosing(false);
  }
  function reload() {
    takeFocus.current = true;
    store.reload();
  }
  const changeLayout = (layout: Layout) => {
    const next = layoutSpace(space, layout);
    if (!next) return false;
    change(next);
    return true;
  };
  const overview = space.id === 'overview';
  const pinnedTo = Object.entries(doc.display_pins ?? {}).filter(([, spaceId]) => spaceId === space.id).map(([id]) => id);
  const background = choice ? {
    '--space-light-wallpaper': wallpaperBackground(choice, 'light'),
    '--space-dark-wallpaper': wallpaperBackground(choice, 'dark'),
    // Text stands on this wallpaper, so it gets the veil the desktop's own wallpaper has: 4.5:1 in both themes.
    '--space-light-dim': wallpaperMinDim(APPEARANCE_WALLPAPERS[choice].colors.light, 'light'),
    '--space-dark-dim': wallpaperMinDim(APPEARANCE_WALLPAPERS[choice].colors.dark, 'dark'),
  } as CSSProperties : undefined;
  return <section className="spaces-workspace" aria-label="Spaces desktop" data-wallpaper={choice}>
    {background && createPortal(<div className="spaces-wallpaper" style={background} aria-hidden="true" />, document.body)}
    {(!overview || !routeFor('/overview')) && <h1 className="om-visually-hidden">{overview ? 'This is your OneMind' : space.name}</h1>}
    {menuSlot && createPortal(<SpaceMenu name={space.name} state={store} retry={store.retry} reload={reload} trigger={nameButton} takeFocus={takeFocus}>{(open, run) => open && <>
      <Group label="Spaces">
        {shown.map((item, index) => <Row key={item.id} icon={spaceIcon(item)} chosen={item.id === space.id} hint={windowWord(windowsIn(item.id))}
          shortcut={index < 10 ? `Alt ${index}` : undefined} onClick={() => run(() => switchTo(item.id))}>{item.name}</Row>)}
      </Group>
      <Group label="Change Spaces">
        <Row icon="plus" off={doc.spaces.length >= MAX_SPACES ? 'No room for more' : undefined} onClick={() => run(openNewSpace)}>New Space</Row>
        {!overview && <Row icon="settings" onClick={() => run(() => setCustomize(true))}>Edit this Space</Row>}
      </Group>
    </>}</SpaceMenu>, menuSlot)}
    {messageSlot && (store.error || issue) && createPortal(<aside className="spaces-messages" aria-label="Space messages">
      {store.error && <p role="alert">Your last change was not saved. {store.error} <Button size="sm" variant="secondary" onClick={() => { nameButton.current?.focus(); store.retry(); }}>Try again</Button> <Button size="sm" variant="secondary" onClick={reload}>Reload from hub</Button></p>}
      {issue && <p role="alert">{issue} <Button size="sm" variant="secondary" onClick={() => { nameButton.current?.focus(); setIssue(''); }}>Close this message</Button></p>}
    </aside>, messageSlot)}
    {overview ? <div className="spaces-page">{routeFor('/overview') ? <ScreenRoutes location="/overview" /> : <p>The overview is not connected yet.</p>}</div>
      : space.kind === 'desktop' ? space.id === 'home' ? <div className="spaces-page"><ScreenRoutes location="/" /></div>
        : <PlainDesktop key={space.id} id={space.id} hasWindows={hasWindows} />
        : space.slots.length ? <Panels key={space.id} space={space} update={change} pick={setPicker}
          focus={focusedPanel?.spaceId === space.id ? focusedPanel : undefined} focusHandled={focusHandled} />
          : <div className="spaces-empty"><p>This space is empty.</p><Button onClick={() => setPicker(-1)}>+ Panel</Button></div>}
    <Dialog open={choosing} title="Spaces" onClose={() => setChoosing(false)}>
      <div className="spaces-thumbnails">
        {shown.map((item, index) => <button type="button" aria-pressed={item.id === space.id} key={item.id} onClick={() => switchTo(item.id)}>
          <LayoutPreview layout={item.kind === 'desktop' ? 'one' : item.layout} />
          <strong>{item.name}</strong><kbd>⌥{index}</kbd>
        </button>)}
      </div>
      <div className="spaces-actions">
        <Button disabled={doc.spaces.length >= MAX_SPACES} onClick={openNewSpace}>New space</Button>
        <Link to="/settings/desktop" onClick={() => setChoosing(false)}>Manage display pins</Link>
      </div>
    </Dialog>
    {creating && <NewSpacePicker close={() => setCreating(false)} install={next => {
      append(next);
      setCreating(false);
    }} />}
    {customize && !overview && <EditSpace key={`edit-${space.id}`} space={space} sites={sites.loading && !sites.data ? undefined : sites.data ?? []} displays={displays} pinnedTo={pinnedTo}
      close={() => setCustomize(false)} update={change} changeLayout={changeLayout} captureWindows={captureWindows}
      addPanel={() => { setCustomize(false); setPicker(-1); }}
      apply={layout => { setCustomize(false); applyLayout(layout); }}
      duplicate={doc.spaces.length < MAX_SPACES ? () => { append({ ...space, id: uuid4(), name: `${space.name.slice(0, 75)} copy` }); setCustomize(false); } : undefined}
      remove={space.id === DESKTOP_ID ? undefined : () => {
        update(current => ({ ...current, active_space_id: current.spaces.find(item => item.id !== space.id)!.id, spaces: current.spaces.filter(item => item.id !== space.id) }));
        setCustomize(false);
      }} />}
    {picker !== null && <ChoosePanel space={space} close={() => setPicker(null)} pick={id => {
      const exists = panelPlacement(space, id);
      if (exists) {
        const next = focusPanelTab(space, exists.slot, exists.tab);
        if (next !== space) change(next);
        setFocusedPanel({ spaceId: space.id, ...exists });
        setIssue('');
      } else {
        const next = addPanel(space, id, picker === -1 ? undefined : picker);
        if (next) {
          change(next);
          setIssue('');
        } else setIssue('This panel has reached its tab limit.');
      }
      setPicker(null);
    }} />}
  </section>;
}
