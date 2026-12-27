// SPDX-License-Identifier: Apache-2.0
import { APPEARANCE_WALLPAPERS, APPEARANCE_WALLPAPER_IDS, Button, Dialog, Icon, StateView, wallpaperBackground, wallpaperMinDim, type NavItem } from '@onemind/ui';
import { uuid4, type components } from '@onemind/sdk';
import { useEffect, useId, useRef, useState, type CSSProperties } from 'react';
import { createPortal } from 'react-dom';
import { Link, useLocation, useNavigate } from 'react-router';
import { useGateway } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useWindowNames } from '../windowIdentity';
import { routeFor, ScreenRoutes } from '../wm/ScreenRoutes';
import { addPanel, clampSplit, editSpace, LAYOUTS, layoutSpace, MAX_SPACES, panelScreen, removePanelTab, selectSpace, SPLIT_MAX, SPLIT_MIN, standalonePanelScreen, type Layout, type Space } from './model';
import { DESKTOP_ID, PAGE_DESKTOP } from './desktopFirst';
import { PlainDesktop } from './PlainDesktop';
import { useSpacesController } from './SpacesController';
import { SavedLayouts, type LayoutWindows } from './SavedLayouts';
import { MenuItem, MenuSection, SpaceMenu } from './SpaceMenu';
import { downloadSpaceKit, NewSpacePicker } from './SpaceKits';
import { LayoutPreview, SpaceLayoutPicker, SpaceWallpaperPicker } from './SpaceAppearance';
import { displayLabel, displayOption, kioskHref, useDisplayTargets, type DisplayTargets } from './displayTargets';
import './spaces.css';

type Site = components['schemas']['GeoSite'];
const paneAreas = ['a', 'b', 'c', 'd'];
const newSpace = (name: string, place_id: string | null = null): Space => ({
  id: uuid4(), name, place_id, kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default',
  slots: place_id ? [{ tabs: ['map'], active_tab: 0 }] : [],
});

function panelTitle(id: string) {
  if (id === 'cloudtak') return 'CloudTAK';
  if (id === 'tak-server') return 'TAK Server';
  return panelScreen(id)?.title ?? id.split('-').map(word => word.charAt(0).toUpperCase() + word.slice(1)).join(' ');
}

function Panels({ space, update, pick }: { space: Space; update: (space: Space) => void; pick: (index: number) => void }) {
  const navigate = useNavigate();
  const { identify } = useWindowNames();
  const style = { gridTemplateAreas: LAYOUTS[space.layout].areas, '--space-split': `${space.split * 100}%` } as CSSProperties;
  function setTab(slotIndex: number, tabIndex: number) {
    update({ ...space, slots: space.slots.map((slot, i) => i === slotIndex ? { ...slot, active_tab: tabIndex } : slot) });
  }
  return <div className="spaces-panels" data-layout={space.layout} style={style}>
    {space.slots.map((slot, index) => {
      const active = slot.tabs[slot.active_tab];
      const screen = active ? standalonePanelScreen(active) : undefined;
      const path = screen?.id === 'map' && space.place_id ? `${screen.path}?site=${encodeURIComponent(space.place_id)}` : screen?.path;
      return <section className="spaces-panel" style={{ gridArea: paneAreas[index] }} key={index} aria-label={`Panel ${index + 1}`}>
        <header className="spaces-panel-tabs">
          <span className="spaces-panel-number" aria-hidden="true">{index + 1}</span>
          <div className="spaces-tab-list" role="group" aria-label={`Tabs in panel ${index + 1}`}>
            {slot.tabs.map((id, tabIndex) => <button key={`${id}-${tabIndex}`} type="button" aria-pressed={tabIndex === slot.active_tab} onClick={() => setTab(index, tabIndex)}>{panelTitle(id)}</button>)}
          </div>
          <Button variant="ghost" size="sm" aria-label={`Add tab to panel ${index + 1}`} onClick={() => pick(index)}><Icon name="plus" size={16} /></Button>
          {screen && path && <Button variant="ghost" size="sm" aria-label={`Pop out ${identify(path).title}`} onClick={() => {
            update(removePanelTab(space, index));
            navigate(path);
          }}><Icon name="external" size={16} /></Button>}
          <Button variant="ghost" size="sm" aria-label={`Close ${active ? panelTitle(active) : 'tab'} in panel ${index + 1}`} onClick={() => update(removePanelTab(space, index))}><Icon name="x" size={16} /></Button>
        </header>
        <div className="spaces-panel-body">{path ? <ScreenRoutes location={path} /> : <p>Panel is not connected yet.</p>}</div>
      </section>;
    })}
    {space.slots.length > 1 && <input
      type="range" aria-label="Resize panel columns" className="spaces-divider" min={SPLIT_MIN} max={SPLIT_MAX} step={0.01}
      value={space.split} onChange={event => update({ ...space, split: clampSplit(event.currentTarget.valueAsNumber) })}
      onPointerDown={event => {
        const rect = event.currentTarget.parentElement?.getBoundingClientRect();
        if (!rect?.width) return;
        event.preventDefault();
        event.currentTarget.focus();
        event.currentTarget.setPointerCapture(event.pointerId);
      }}
      onPointerMove={event => {
        if (!event.currentTarget.hasPointerCapture(event.pointerId)) return;
        const rect = event.currentTarget.parentElement?.getBoundingClientRect();
        if (rect?.width) update({ ...space, split: clampSplit((event.clientX - rect.left) / rect.width) });
      }}
    />}
  </div>;
}

function Customize({ space, sites, displays, open, close, update, duplicate, remove }: {
  space: Space; sites: Site[]; displays: DisplayTargets; open: boolean; close: () => void;
  update: (space: Space) => void; duplicate?: () => void; remove?: () => void;
}) {
  const [name, setName] = useState(space.name);
  const [deleting, setDeleting] = useState(false);
  const [warning, setWarning] = useState('');
  const displayHelp = useId();
  const available = displays.monitors.filter(monitor => monitor.enabled);
  return <Dialog open={open} title="Customize space" onClose={close}>
    <div className="spaces-form">
      <label>Name <input value={name} maxLength={80} onChange={event => setName(event.currentTarget.value)} onBlur={() => {
        if (name.trim()) update({ ...space, name: name.trim() });
        else setName(space.name);
      }} /></label>
      <label>Place <select value={space.place_id ?? ''} onChange={event => update({ ...space, place_id: event.currentTarget.value || null })}>
        <option value="">All places</option>
        {space.place_id && !sites.some(site => site.id === space.place_id) && <option value={space.place_id}>Unknown place</option>}
        {sites.map(site => <option value={site.id} key={site.id}>{site.name}</option>)}
      </select></label>
      <label>Kind <select value={space.kind} onChange={event => update({ ...space, kind: event.currentTarget.value as Space['kind'] })}>
        <option value="panels">Panels</option><option value="desktop">Full desktop</option>
      </select></label>
      <label>Layout display <select value={space.display_id ?? ''} aria-describedby={displayHelp} onChange={event => {
        const value = event.currentTarget.value;
        if (!value || available.some(monitor => monitor.connector === value)) update({ ...space, display_id: value || null });
      }}>
        <option value="">Default display</option>
        {space.display_id && !available.some(monitor => monitor.connector === space.display_id)
          && <option value={space.display_id} disabled>{displayLabel(displays, space.display_id)}</option>}
        {available.map(monitor => <option value={monitor.connector} key={monitor.connector}>{displayOption(monitor)}</option>)}
      </select></label>
      <p className="om-hint" id={displayHelp}>This hint is saved with the layout. <Link to="/settings/desktop" onClick={close}>Pin a Space in Desktop settings</Link> to show it in the display viewer.</p>
    </div>
    <SpaceWallpaperPicker wallpaper={space.wallpaper} select={wallpaper => update({ ...space, wallpaper })} />
    {warning && <p role="alert">{warning}</p>}
    <div className="spaces-actions">
      <Button variant="secondary" onClick={() => {
        try { downloadSpaceKit(space); setWarning(''); }
        catch (cause) { setWarning(cause instanceof Error ? cause.message : 'Could not download the Space kit.'); }
      }}>Save as kit</Button>
      <Button variant="secondary" onClick={duplicate} disabled={!duplicate}>Duplicate</Button>
      {remove && <Button variant="danger" onClick={() => deleting ? remove() : setDeleting(true)}>{deleting ? 'Confirm delete' : 'Delete'}</Button>}
    </div>
  </Dialog>;
}

/** Where the parts of a Space that must work while an app is in front are drawn, outside the inert page. */
export interface SpaceSlots {
  /** In the menu bar: the Space's name and its menu. */
  menuSlot: HTMLElement | null;
  /** Under the menu bar: what a person must see without opening the menu. */
  messageSlot: HTMLElement | null;
}

export function SpacesWorkspace({ nav, captureWindows, restoreWindows, hasWindows, menuSlot, messageSlot }: { nav: NavItem[]; hasWindows: boolean } & LayoutWindows & SpaceSlots) {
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
  const [layoutPicker, setLayoutPicker] = useState(false);
  const [picker, setPicker] = useState<number | null>(null);
  const [issue, setIssue] = useState('');
  const nameButton = useRef<HTMLButtonElement>(null);
  const takeFocus = useRef(false);
  const { doc, update } = store;
  const space = doc?.spaces.find(s => s.id === doc.active_space_id);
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
      const target = match ? doc?.spaces[Number(match[1])] : undefined;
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
  const change = (next: Space) => update(current => editSpace(current, next));
  const changeLayout = (layout: Layout) => {
    const next = layoutSpace(space, layout);
    if (!next) return false;
    change(next);
    return true;
  };
  const overview = space.id === 'overview';
  // Nothing a person sets on the page's own Desktop would be kept, so it offers no settings yet.
  const fixed = overview || (PAGE_DESKTOP && space.id === DESKTOP_ID);
  const pinnedDisplays = Object.entries(doc.display_pins ?? {}).filter(([, spaceId]) => spaceId === space.id);
  // Nothing is said about the place while the hub is still being asked for it.
  const placeName = space.place_id && !(sites.loading && !sites.data)
    ? sites.data?.find(site => site.id === space.place_id)?.name ?? 'Unknown place' : undefined;
  const panelOptions = [...nav.filter(item => item.id !== 'home' && item.id !== 'spaces'), ...['legacy', 'fabric', 'apps', 'health'].flatMap(id => {
    const screen = panelScreen(id);
    return screen && !nav.some(item => item.id === id) ? [{ id, label: screen.title, icon: screen.icon }] : [];
  })];
  const background = choice ? {
    '--space-light-wallpaper': wallpaperBackground(choice, 'light'),
    '--space-dark-wallpaper': wallpaperBackground(choice, 'dark'),
    // Text stands on this wallpaper, so it gets the veil the desktop's own wallpaper has: 4.5:1 in both themes.
    '--space-light-dim': wallpaperMinDim(APPEARANCE_WALLPAPERS[choice].colors.light, 'light'),
    '--space-dark-dim': wallpaperMinDim(APPEARANCE_WALLPAPERS[choice].colors.dark, 'dark'),
  } as CSSProperties : undefined;
  return <section className="spaces-workspace" style={background} aria-label="Spaces desktop" data-wallpaper={choice}>
    {(!overview || !routeFor('/overview')) && <h1 className="om-visually-hidden">{overview ? 'This is your OneMind' : space.name}</h1>}
    {menuSlot && createPortal(<SpaceMenu name={space.name} state={store} retry={store.retry} reload={reload} trigger={nameButton} takeFocus={takeFocus}>{(open, run) => <>
      {open && <MenuSection title="Spaces">
        {doc.spaces.map((item, index) => <MenuItem key={item.id} chosen={item.id === space.id} shortcut={index < 10 ? `Alt+${index}` : undefined} onClick={() => run(() => switchTo(item.id))}>{item.name}</MenuItem>)}
        <MenuItem disabled={doc.spaces.length >= MAX_SPACES} onClick={() => run(openNewSpace)}>New Space</MenuItem>
      </MenuSection>}
      {!fixed && <div className="dsk-space-section" role="group" aria-label="This Space">
        {open && space.kind === 'panels' && <>
          <MenuItem onClick={() => run(() => setPicker(-1))}>Add a panel</MenuItem>
          <MenuItem hint={LAYOUTS[space.layout].label} onClick={() => run(() => setLayoutPicker(true))}>Arrange panels</MenuItem>
        </>}
        <SavedLayouts key={space.id} space={space} change={change} captureWindows={captureWindows} restoreWindows={restoreWindows} open={open} run={run} />
        {open && <MenuItem onClick={() => run(() => setCustomize(true))}>Customize this Space</MenuItem>}
      </div>}
      {open && (placeName || space.display_id || pinnedDisplays.length > 0) && <div className="dsk-space-section dsk-space-facts">
        {placeName && <p>Place · {placeName}</p>}
        {space.display_id && <p>Layout display · {displayLabel(displays, space.display_id)}</p>}
        {pinnedDisplays.map(([id]) => <p key={id}>Pinned to <a href={kioskHref(id)} target="_blank" rel="noopener">{displayLabel(displays, id)}</a></p>)}
        {pinnedDisplays.length > 0 && <p><Link to="/settings/desktop" onClick={() => run(() => {})}>Manage display pins</Link></p>}
      </div>}
    </>}</SpaceMenu>, menuSlot)}
    {messageSlot && (store.error || issue) && createPortal(<aside className="spaces-messages" aria-label="Space messages">
      {store.error && <p role="alert">Your last change was not saved. {store.error} <Button size="sm" variant="secondary" onClick={() => { nameButton.current?.focus(); store.retry(); }}>Try again</Button> <Button size="sm" variant="secondary" onClick={reload}>Reload from hub</Button></p>}
      {issue && <p role="alert">{issue} <Button size="sm" variant="secondary" onClick={() => { nameButton.current?.focus(); setIssue(''); }}>Close this message</Button></p>}
    </aside>, messageSlot)}
    {overview ? <div className="spaces-page">{routeFor('/overview') ? <ScreenRoutes location="/overview" /> : <p>The overview is not connected yet.</p>}</div>
      : space.kind === 'desktop' ? space.id === 'home' ? <div className="spaces-page"><ScreenRoutes location="/" /></div>
        : <PlainDesktop key={space.id} id={space.id} hasWindows={hasWindows} />
        : space.slots.length ? <Panels space={space} update={change} pick={setPicker} />
          : <div className="spaces-empty"><p>This space is empty.</p><Button onClick={() => setPicker(-1)}>+ Panel</Button></div>}
    <Dialog open={choosing} title="Spaces" onClose={() => setChoosing(false)}>
      <div className="spaces-thumbnails">
        {doc.spaces.map((item, index) => <button type="button" aria-pressed={item.id === space.id} key={item.id} onClick={() => switchTo(item.id)}>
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
    {layoutPicker && <SpaceLayoutPicker key={space.id} active={space.layout} select={changeLayout} close={() => setLayoutPicker(false)} />}
    {customize && <Customize key={space.id} space={space} sites={sites.data ?? []} displays={displays} open close={() => setCustomize(false)} update={change}
      duplicate={doc.spaces.length < MAX_SPACES ? () => { append({ ...space, id: uuid4(), name: `${space.name.slice(0, 75)} copy` }); setCustomize(false); } : undefined}
      remove={() => {
        update(current => ({ ...current, active_space_id: current.spaces[0]!.id, spaces: current.spaces.filter(item => item.id !== space.id) }));
        setCustomize(false);
      }} />}
    <Dialog open={picker !== null} title="Choose a panel" onClose={() => setPicker(null)}>
      <div className="spaces-actions">{panelOptions.map(item => <Button key={item.id} variant="secondary" size="sm" onClick={() => {
        const next = addPanel(space, item.id, picker === -1 ? undefined : picker ?? undefined);
        if (next) { change(next); setIssue(''); }
        else setIssue('This panel has reached its tab limit.');
        setPicker(null);
      }}><Icon name={item.icon} size={16} /> {item.label}</Button>)}</div>
    </Dialog>
  </section>;
}
