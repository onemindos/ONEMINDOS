// SPDX-License-Identifier: Apache-2.0
import { APPEARANCE_WALLPAPER_IDS, Button, Dialog, Icon, StateView, wallpaperBackground } from '@onemind/ui';
import { uuid4, type components } from '@onemind/sdk';
import { useEffect, useId, useState, type CSSProperties } from 'react';
import { Link, useLocation, useNavigate } from 'react-router';
import { useBuiltinApps } from '../../apps/registry';
import type { CatalogApp } from '../../api/types';
import { useGateway } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { BrowserWindowView } from '../BrowserWindow';
import { href } from '../routes';
import { routeFor, ScreenRoutes } from '../wm/ScreenRoutes';
import { addPanel, clampSplit, editSpace, LAYOUTS, layoutSpace, panelScreen, removePanelTab, selectSpace, spaceCapacity, SPLIT_MAX, SPLIT_MIN, type Layout, type Space } from './model';
import { useSpacesController } from './SpacesController';
import { SavedLayouts, type LayoutWindows } from './SavedLayouts';
import { downloadSpaceKit, NewSpacePicker } from './SpaceKits';
import { SpaceLayoutPicker, SpaceWallpaperPicker } from './SpaceAppearance';
import { displayLabel, displayOption, kioskHref, useDisplayTargets, type DisplayTargets } from './displayTargets';
import { SpaceChoices } from './SpaceChoices';
import { browserTab, useWorkBrowsers } from './workBrowsers';
import { panelChoices, resolvePanel, type PanelAccess } from './panelResolver';
import { SpacePlaceContext } from './spacePlace';
import './spaces.css';

type Site = components['schemas']['GeoSite'];
const paneAreas = ['a', 'b', 'c', 'd'];
const newSpace = (name: string, place_id: string | null = null): Space => ({
  id: uuid4(), name, place_id, kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default',
  slots: place_id ? [{ tabs: ['map'], active_tab: 0 }] : [],
});


function panelTitle(id: string, browsers: CatalogApp[]) {
  if (id.startsWith('browser-')) return browsers.find(app => browserTab(app.id) === id)?.name || 'Browser';
  return panelScreen(id)?.title ?? id.split('-').map(word => word.charAt(0).toUpperCase() + word.slice(1)).join(' ');
}

function BrowserPanel({ app }: { app: CatalogApp }) {
  const { api } = useSignedIn();
  const [open, setOpen] = useState(false);
  const name = app.name || app.id;
  return open ? <BrowserWindowView appId={app.id} name={name} api={api} onClosed={() => setOpen(false)} />
    : <Button onClick={() => setOpen(true)}>Open {name}</Button>;
}

function Panels({ space, update, pick, browsers, access }: {
  space: Space; update: (space: Space) => void; pick: (index: number) => void; browsers: CatalogApp[]; access: PanelAccess;
}) {
  const navigate = useNavigate();
  const style = { gridTemplateAreas: LAYOUTS[space.layout].areas, '--space-split': `${space.split * 100}%` } as CSSProperties;
  function setTab(slotIndex: number, tabIndex: number) {
    update({ ...space, slots: space.slots.map((slot, i) => i === slotIndex ? { ...slot, active_tab: tabIndex } : slot) });
  }
  return <div className="spaces-panels" data-layout={space.layout} style={style}>
    {space.slots.map((slot, index) => {
      const active = slot.tabs[slot.active_tab];
      const title = active ? panelTitle(active, browsers) : 'tab';
      const browser = browsers.find(app => browserTab(app.id) === active);
      const screen = active ? resolvePanel(active, access) : undefined;
      const path = browser ? href.browser(browser.id) : (screen?.id === 'map' || screen?.id === 'projects' || screen?.id === 'rooms') && space.place_id ? `${screen.path}?site=${encodeURIComponent(space.place_id)}` : screen?.path;
      return <section className="spaces-panel" style={{ gridArea: paneAreas[index] }} key={index} aria-label={`Panel ${index + 1}`}>
        <header className="spaces-panel-tabs">
          <span className="spaces-panel-number" aria-hidden="true">{index + 1}</span>
          <div className="spaces-tab-list" role="group" aria-label={`Tabs in panel ${index + 1}`}>
            {slot.tabs.map((id, tabIndex) => <button key={`${id}-${tabIndex}`} type="button" aria-pressed={tabIndex === slot.active_tab} onClick={() => setTab(index, tabIndex)}>{panelTitle(id, browsers)}</button>)}
          </div>
          <Button variant="ghost" size="sm" aria-label={`Add tab to panel ${index + 1}`} onClick={() => pick(index)}><Icon name="plus" size={16} /></Button>
          {path && <Button variant="ghost" size="sm" aria-label={`Pop out ${title}`} onClick={() => {
            update(removePanelTab(space, index));
            navigate(path);
          }}><Icon name="external" size={16} /></Button>}
          <Button variant="ghost" size="sm" aria-label={`Close ${title} in panel ${index + 1}`} onClick={() => update(removePanelTab(space, index))}><Icon name="x" size={16} /></Button>
        </header>
        <div className="spaces-panel-body"><SpacePlaceContext.Provider value={space.place_id ?? null}>
          {browser ? <BrowserPanel key={browser.id} app={browser} />
            : path ? <ScreenRoutes location={path} />
            : <p role="status">{active?.startsWith('browser-') ? 'This browser is unavailable for this account.' : 'This tab is unavailable. Keep it for later, or use Add tab to open a panel you can use.'}</p>}
        </SpacePlaceContext.Provider></div>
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
  const [group, setGroup] = useState(space.group ?? '');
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
      <label>Group <input value={group} maxLength={40} onChange={event => setGroup(event.currentTarget.value)} onBlur={() => {
        // eslint-disable-next-line no-control-regex
        if (/[\x00-\x1f\x7f]/.test(group)) {
          setWarning('Enter a group name on one line.');
          setGroup(space.group ?? '');
          return;
        }
        const value = group.trim();
        setGroup(value);
        setWarning('');
        if ((space.group ?? '') !== value) update({ ...space, group: value || null });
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

export function SpacesWorkspace({ access: baseAccess, captureWindows, restoreWindows }: { access: PanelAccess } & LayoutWindows) {
  const { token, mock } = useSignedIn();
  const browsers = useWorkBrowsers();
  const builtins = useBuiltinApps();
  const access = { ...baseAccess, builtinIds: builtins.error ? [] : builtins.data?.filter(app => app.state !== 'unavailable').map(app => app.id) };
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
  const [menu, setMenu] = useState(false);
  const [creating, setCreating] = useState(false);
  const [customize, setCustomize] = useState(false);
  const [layoutPicker, setLayoutPicker] = useState(false);
  const [picker, setPicker] = useState<number | null>(null);
  const [issue, setIssue] = useState('');
  const { doc, update } = store;
  const space = doc?.spaces.find(s => s.id === doc.active_space_id);
  const choice = APPEARANCE_WALLPAPER_IDS.find(id => id === space?.wallpaper);

  useEffect(() => {
    if (!doc) return;
    if (chooser) { setMenu(true); navigate('/', { replace: true }); }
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
    if (!match && doc.spaces.length >= spaceCapacity(doc)) { setIssue('Delete a space before making one for this place.'); }
    else {
      setIssue('');
      const next = match ?? newSpace(target.name, target.id);
      update(current => {
        const existing = current.spaces.find(item => item.place_id === target.id);
        if (existing) return selectSpace(current, existing.id);
        if (current.spaces.length >= spaceCapacity(current)) return current;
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
    ? <div><p role="alert">Could not open Spaces. {store.error}</p><Button onClick={store.reload}>Try again</Button></div>
    : <StateView state="loading" what="Your spaces" />;

  function switchTo(id: string) {
    update(current => selectSpace(current, id));
    setMenu(false);
  }
  function openNewSpace() {
    setMenu(false);
    setCreating(true);
  }
  function append(next: Space) {
    update(current => current.spaces.length >= spaceCapacity(current) ? current
      : { ...current, active_space_id: next.id, spaces: [...current.spaces, next] });
    setMenu(false);
  }
  const change = (next: Space) => update(current => editSpace(current, next));
  const changeLayout = (layout: Layout) => {
    const next = layoutSpace(space, layout);
    if (!next) return false;
    change(next);
    return true;
  };
  const canAdd = doc.spaces.length < spaceCapacity(doc);
  const overview = space.id === 'overview';
  const pinnedDisplays = Object.entries(doc.display_pins ?? {}).filter(([, spaceId]) => spaceId === space.id);
  const background = choice ? {
    '--space-light-wallpaper': wallpaperBackground(choice, 'light'),
    '--space-dark-wallpaper': wallpaperBackground(choice, 'dark'),
  } as CSSProperties : undefined;
  return <section className="spaces-workspace" style={background} aria-label="Spaces desktop" data-wallpaper={choice}>
    <header className="spaces-toolbar">
      <Button variant="secondary" size="sm" onClick={() => setMenu(true)}>Spaces</Button>
      {overview && routeFor('/overview') ? <strong>{space.name}</strong> : <h1>{overview ? 'This is your OneMind' : space.name}</h1>}
      {!overview && <SavedLayouts key={space.id} space={space} change={change} captureWindows={captureWindows} restoreWindows={restoreWindows} />}
      <span>{sites.data?.find(site => site.id === space.place_id)?.name ?? (space.place_id ? 'Unknown place' : 'All places')}</span>
      {space.display_id && <span>Layout display · {displayLabel(displays, space.display_id)}</span>}
      {pinnedDisplays.map(([id]) => <span key={id}>Pinned to <a href={kioskHref(id)} target="_blank" rel="noopener">{displayLabel(displays, id)}</a></span>)}
      <span className="spaces-save-status" role="status">{store.error ? 'Changes not saved' : store.pending ? 'Saving…' : 'Saved on hub'}</span>
      {overview && <Button variant="secondary" size="sm" disabled={!canAdd} onClick={openNewSpace}>New space</Button>}
      {!overview && space.kind === 'panels' && <>
        <Button variant="secondary" size="sm" onClick={() => setPicker(-1)}>+ Panel</Button>
        <Button variant="secondary" size="sm" onClick={() => setLayoutPicker(true)}>Layout · {LAYOUTS[space.layout].label}</Button>
      </>}
      {!overview && <Button variant="secondary" size="sm" onClick={() => setCustomize(true)}>Customize</Button>}
    </header>
    {store.error && <p role="alert">{store.error} <Button size="sm" variant="secondary" onClick={store.retry}>Retry save</Button> <Button size="sm" variant="secondary" onClick={store.reload}>Reload from hub</Button></p>}
    {issue && <p role="alert">{issue}</p>}
    {overview ? (routeFor('/overview') ? <ScreenRoutes location="/overview" /> : <p>The overview is not connected yet.</p>)
      : space.kind === 'desktop' ? <ScreenRoutes location="/" />
        : space.slots.length ? <Panels space={space} update={change} pick={setPicker} browsers={browsers} access={access} />
          : <div className="spaces-empty"><p>This space is empty.</p><Button onClick={() => setPicker(-1)}>+ Panel</Button></div>}
    <Dialog open={menu} title="Spaces" onClose={() => setMenu(false)}>
      <SpaceChoices spaces={doc.spaces} active={space.id} choose={switchTo} />
      <div className="spaces-actions">
        <Button disabled={!canAdd} onClick={openNewSpace}>New space</Button>
        <Link to="/settings/desktop" onClick={() => setMenu(false)}>Manage display pins</Link>
      </div>
    </Dialog>
    {creating && <NewSpacePicker access={access} browserId={browsers[0]?.id} close={() => setCreating(false)} install={next => {
      append(next);
      setCreating(false);
    }} />}
    {layoutPicker && <SpaceLayoutPicker key={space.id} active={space.layout} select={changeLayout} close={() => setLayoutPicker(false)} />}
    {customize && <Customize key={space.id} space={space} sites={sites.data ?? []} displays={displays} open close={() => setCustomize(false)} update={change}
      duplicate={canAdd ? () => { append({ ...space, id: uuid4(), name: `${space.name.slice(0, 75)} copy` }); setCustomize(false); } : undefined}
      remove={() => {
        update(current => ({ ...current, active_space_id: current.spaces[0]!.id, spaces: current.spaces.filter(item => item.id !== space.id) }));
        setCustomize(false);
      }} />}
    <Dialog open={picker !== null} title="Choose a panel" onClose={() => setPicker(null)}>
      <div className="spaces-actions">{panelChoices(access).map(item => <Button key={item.id} variant="secondary" size="sm" onClick={() => {
        const next = addPanel(space, item.id, picker === -1 ? undefined : picker ?? undefined);
        if (next) { change(next); setIssue(''); }
        else setIssue('This panel has reached its tab limit.');
        setPicker(null);
      }}><Icon name={item.icon} size={16} /> {item.title}</Button>)}</div>
    </Dialog>
  </section>;
}
