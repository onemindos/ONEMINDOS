// SPDX-License-Identifier: Apache-2.0
import { useEffect, useId, useRef, useState, type DragEvent, type ReactNode, type RefObject } from 'react';
import type { LucideIcon } from 'lucide-react';
import { Link } from 'react-router';
import { Button, ContextMenu, Icon, type ContextAction, type IconName } from '@onemind/ui';
import { href } from '../../shell/routes';
import './files.css';

export type FileView = 'icons' | 'list';
export type Place = { id: string; label: string; icon: IconName | LucideIcon; pick?: () => void; href?: string; count?: number; dragOver?: (event: DragEvent) => void; drop?: (event: DragEvent) => void };
function PlaceIcon({ icon }: { icon: Place['icon'] }) {
  if (typeof icon === 'string') return <Icon name={icon} size={17} />;
  const Glyph = icon;
  return <Glyph size={17} aria-hidden="true" />;
}
const viewKey = 'onemind.files.view';
const freeSpace = (target: EventTarget | null, area: HTMLElement) => target instanceof Element && area.contains(target)
  && !target.closest('[data-file-path], button, a, input, textarea, select, summary, [role="menu"], [role="dialog"]');

export function FilesMenu({ label, actions, kiosk = false }: { label: string; actions: ContextAction[]; kiosk?: boolean }) {
  return <ContextMenu label={label} actions={actions} kiosk={kiosk}>{(trigger, hint) =>
    <button type="button" className="files-icon-button" {...trigger} {...hint} aria-label={label} title={label}
      onClick={event => event.currentTarget.dispatchEvent(new KeyboardEvent('keydown', { key: 'ContextMenu', bubbles: true, cancelable: true }))}>⋯</button>
  }</ContextMenu>;
}

export function FilesFrame({ groups, active, search, onSearch, previous, next, actions, folderMenu, showMaintenance, children }: {
  groups: { label: string; places: Place[] }[]; active: string; search: string;
  onSearch: (query: string) => void; previous?: () => void; next?: () => void; actions: ContextAction[]; folderMenu: boolean; showMaintenance: boolean;
  children: (slots: { nav: HTMLElement | null; footer: HTMLElement | null; menu: HTMLElement | null; overlay: HTMLElement | null; view: FileView; selection: HTMLElement | null; searchOpen: boolean; clearSelection: RefObject<(() => void) | undefined>; setBrowser: (mounted: boolean) => void }) => ReactNode;
}) {
  const [selection, setSelection] = useState<HTMLDivElement | null>(null);
  const [browser, setBrowser] = useState(false);
  const [nav, setNav] = useState<HTMLDivElement | null>(null);
  const [menu, setMenu] = useState<HTMLDivElement | null>(null);
  const [overlay, setOverlay] = useState<HTMLDivElement | null>(null);
  const [footer, setFooter] = useState<HTMLDivElement | null>(null);
  const [view, setView] = useState<FileView>(() => {
    try { return window.localStorage.getItem(viewKey) === 'list' ? 'list' : 'icons'; } catch { return 'icons'; }
  });
  const [placesOpen, setPlacesOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(!!search);
  const [query, setQuery] = useState(search);
  const clearSelection = useRef<(() => void) | undefined>(undefined);
  const blankPress = useRef<{ x: number; y: number } | undefined>(undefined);
  const searchTimer = useRef<number | undefined>(undefined);
  const composing = useRef(false);
  const input = useRef<HTMLInputElement>(null);
  const placesButton = useRef<HTMLButtonElement>(null);
  const searchButton = useRef<HTMLButtonElement>(null);
  const placesId = useId();
  const searchId = useId();
  const changeView = () => {
    const next = view === 'icons' ? 'list' : 'icons';
    setView(next);
    try { window.localStorage.setItem(viewKey, next); } catch { /* private browsing */ }
  };
  useEffect(() => { if (searchOpen) input.current?.focus(); }, [searchOpen]);
  useEffect(() => () => window.clearTimeout(searchTimer.current), []);
  const scheduleSearch = (value: string, immediate = false) => {
    window.clearTimeout(searchTimer.current);
    const next = value.trim();
    if (next !== search) onSearch('');
    if (composing.current || next.length < 2) return;
    if (immediate) onSearch(next);
    else searchTimer.current = window.setTimeout(() => onSearch(next), 300);
  };
  const openSearch = () => {
    clearSelection.current?.();
    setSearchOpen(true);
    input.current?.focus();
  };
  const resetSearch = () => {
    window.clearTimeout(searchTimer.current);
    composing.current = false;
    setSearchOpen(false);
    setQuery('');
    onSearch('');
  };
  const closeSearch = () => {
    resetSearch();
    searchButton.current?.focus();
  };
  const current = groups.flatMap(group => group.places).find(place => place.id === active);
  return <section className="files-frame" aria-label="Browse files"
    onKeyDown={event => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'f'
        && !(event.target instanceof Element && event.target.closest('[role=dialog]'))) {
        event.preventDefault(); event.stopPropagation();
        openSearch();
      } else if (event.key === 'Escape' && !event.defaultPrevented && !(event.target instanceof Element && event.target.closest('input, textarea, select, [role=dialog]'))) {
        if (searchOpen) closeSearch();
        else previous?.();
      }
    }}>
    <header className="files-toolbar">
      <button ref={placesButton} type="button" className="files-icon-button files-places-toggle" aria-label="Places" aria-expanded={placesOpen}
        aria-controls={placesId} onClick={() => setPlacesOpen(!placesOpen)}><Icon name="menu" size={18} /></button>
      <div ref={setNav} className="files-toolbar-path" />
      {(!browser || search) && <div className="files-toolbar-place">
        <button type="button" className="files-icon-button" aria-label="Back" title="Back" disabled={!searchOpen && !previous}
          onClick={searchOpen ? closeSearch : previous}>‹</button>
        <button type="button" className="files-icon-button" aria-label="Forward" title="Forward" disabled={searchOpen || !next} onClick={next}>›</button>
        <span>{search ? 'Search' : current?.label ?? 'Files'}</span>
      </div>}
      <button type="button" className="files-icon-button" aria-label={view === 'icons' ? 'Show list' : 'Show icons'}
        title={view === 'icons' ? 'Show list' : 'Show icons'} onClick={changeView}><Icon name={view === 'icons' ? 'list' : 'apps'} size={18} /></button>
      <button ref={searchButton} type="button" className="files-icon-button" aria-label="Search files" title="Search files"
        aria-expanded={searchOpen} aria-controls={searchOpen ? searchId : undefined} onClick={() => searchOpen ? closeSearch() : openSearch()}><Icon name="search" size={18} /></button>
      <div ref={setMenu} className="files-toolbar-menu" />
      {(!folderMenu || search) && actions.length > 0 && <div className="files-toolbar-menu-fallback"><FilesMenu label="Files menu" actions={actions} /></div>}
    </header>
    {searchOpen && <form id={searchId} className="files-search" role="search" onSubmit={event => {
      event.preventDefault(); scheduleSearch(query, true);
    }} onKeyDown={event => { if (event.key === 'Escape' && !event.nativeEvent.isComposing) { event.stopPropagation(); closeSearch(); } }}>
      <input ref={input} aria-label="Search every place" placeholder="Search every place" value={query}
        onChange={event => { setQuery(event.target.value); scheduleSearch(event.target.value); }}
        onCompositionStart={() => { composing.current = true; window.clearTimeout(searchTimer.current); }}
        onCompositionEnd={event => { composing.current = false; scheduleSearch(event.currentTarget.value); }} maxLength={200} />
      <Button size="sm" type="button" variant="ghost" onClick={closeSearch}>Close search</Button>
    </form>}
    <div ref={setSelection} className="files-selection-slot" />
    <div className="files-workspace">
      <nav id={placesId} className="files-places" data-open={placesOpen} aria-label="Places">
        {groups.filter(group => group.places.length).map(group => <section key={group.label}>
          <h2 className="dash-files-head">{group.label}</h2>
          <ul className="dash-files-list">{group.places.map(place => <li key={place.id}>
            {place.href ? <Link className="dash-files-item" to={place.href}><PlaceIcon icon={place.icon} />{place.label}</Link>
              : <button type="button" className="dash-files-item" aria-label={place.label} aria-description={place.count ? `${place.count} waiting` : undefined}
                aria-pressed={place.id === active} onDragOver={place.dragOver} onDrop={place.drop} onClick={() => {
                place.pick?.(); resetSearch(); setPlacesOpen(false);
                if (placesOpen) placesButton.current?.focus();
              }}><PlaceIcon icon={place.icon} /><span className="dash-files-label">{place.label}</span>
                {!!place.count && <span className="dash-files-n" aria-hidden="true">{place.count}</span>}</button>}
          </li>)}</ul>
        </section>)}
      </nav>
      <div className="files-content" role="region" aria-label="Files contents"
        onPointerDownCapture={event => {
          blankPress.current = event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && freeSpace(event.target, event.currentTarget)
            ? { x: event.clientX, y: event.clientY } : undefined;
        }}
        onPointerMoveCapture={event => {
          const start = blankPress.current;
          if (start && Math.hypot(event.clientX - start.x, event.clientY - start.y) > 4) blankPress.current = undefined;
        }}
        onPointerCancelCapture={() => { blankPress.current = undefined; }}
        onDragStartCapture={() => { blankPress.current = undefined; }}
        onContextMenuCapture={() => { blankPress.current = undefined; }}
        onClick={event => {
          const start = blankPress.current;
          blankPress.current = undefined;
          if (start && !event.metaKey && !event.ctrlKey && !event.shiftKey && freeSpace(event.target, event.currentTarget)
            && Math.hypot(event.clientX - start.x, event.clientY - start.y) <= 4) clearSelection.current?.();
        }}>
        {children({ nav, footer, menu, overlay, view, selection, searchOpen, clearSelection, setBrowser })}
      </div>
    </div>
    <footer className="files-status"><div ref={setFooter} className="files-counts" />
      {showMaintenance && <><Link to={href.storage}>Storage</Link><Link to={href.backups}>Backups</Link></>}
    </footer>
    <div ref={setOverlay} className="files-overlay" />
  </section>;
}
