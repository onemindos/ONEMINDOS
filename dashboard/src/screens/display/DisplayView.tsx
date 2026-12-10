// SPDX-License-Identifier: Apache-2.0
import { APPEARANCE_WALLPAPER_IDS, Button, WallpaperSurface, wallpaperBackground } from '@onemind/ui';
import type { components } from '@onemind/sdk';
import type { CSSProperties } from 'react';
import { Link, useMatch, useSearchParams } from 'react-router';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useShell } from '../../shell/Shell';
import { inKiosk } from '../../shell/lock/state';
import { showsNav } from '../../shell/roles';
import { SpacePlaceContext } from '../../shell/spaces/spacePlace';
import { ScreenRoutes } from '../../shell/wm/ScreenRoutes';
import { SCREENS } from '../registry';
import { DISPLAY_PATH } from './screen';
import './display.css';

type Space = components['schemas']['Space'];

const LAYOUT_AREAS: Record<Space['layout'], string> = {
  one: '"a"',
  two: '"a b"',
  'main-side': '"a b"',
  'main-two': '"a b" "a c"',
  grid: '"a b" "c d"',
};
const PANELS = ['a', 'b', 'c', 'd'];

function DisplayPanel({ id, place, kiosk }: { id?: string; place: Space['place_id']; kiosk: boolean }) {
  const { role, view } = useShell();
  // Saved tabs are screen IDs. Render only registered static routes, never a saved URL.
  const screen = SCREENS.find(item => item.id === id && !item.path.includes(':') && item.id !== 'spaces');
  if (!screen) return <p>Panel is not connected yet.</p>;
  if (role === undefined && view === 'unknown') return <p role="status">Checking your role…</p>;
  if (!showsNav(screen.id, view, role) || (screen.id === 'troubleshoot' && role !== 'owner')) {
    return <p>This panel is unavailable for your account.</p>;
  }
  const path = screen.id === 'map' && place ? `${screen.path}?site=${encodeURIComponent(place)}` : screen.path;
  return <>
    <h2>{screen.title}</h2>
    <div inert={kiosk || undefined}>
      <SpacePlaceContext.Provider value={place ?? null}><ScreenRoutes location={path} /></SpacePlaceContext.Provider>
    </div>
  </>;
}

export function DisplayView() {
  const { token, mock } = useSignedIn();
  const client = useGateway(token);
  const match = useMatch(DISPLAY_PATH);
  const displayId = match?.params.displayId ?? '';
  const [params] = useSearchParams();
  const kiosk = params.get('kiosk') === '1' || inKiosk();
  const { data, error, loading, reload } = usePoll(
    () => mock ? Promise.resolve(undefined) : viaSdk(() => client.me.spaces.get()),
    mock ? 0 : 30_000,
  );
  const pins = data?.spaces.display_pins;
  const spaceId = pins && Object.hasOwn(pins, displayId) ? pins[displayId] : undefined;
  const forbidden = error?.code === 'permission_denied' || error?.code === 'unauthenticated';
  const disconnected = mock || error?.status === 404 || (!error && !pins);
  const space = forbidden || disconnected ? undefined : data?.spaces.spaces.find(item => item.id === spaceId);
  const wallpaper = APPEARANCE_WALLPAPER_IDS.find(id => id === space?.wallpaper);
  const tabs = space?.kind === 'desktop' ? ['home'] : space?.slots.map(slot => slot.tabs[slot.active_tab]);
  const overview = space?.id === 'overview' && SCREENS.some(screen => screen.id === 'overview');
  const panels = overview && !tabs?.length ? ['overview'] : tabs;
  const layout = space?.kind === 'desktop' ? 'one' : space?.layout ?? 'one';
  const grid = { gridTemplateAreas: LAYOUT_AREAS[layout], '--display-split': `${space?.split ?? 0.5}fr`, '--display-rest': `${1 - (space?.split ?? 0.5)}fr` } as CSSProperties;
  return <div className="dash-display" data-wallpaper={wallpaper}>
    {wallpaper && <WallpaperSurface className="dash-display-wallpaper" layers={[wallpaperBackground(wallpaper, 'light'), wallpaperBackground(wallpaper, 'dark')]} />}
    <header className="dash-display-header">
      <h1>{space?.name ?? 'Pinned display'}</h1>
      <span>{displayId}</span>
      {!kiosk && <Link to="/settings/desktop">Display settings</Link>}
    </header>
    {loading ? <p role="status">Loading display pin…</p>
      : forbidden ? <p role="status">Display pins are unavailable for your account.</p>
      : disconnected ? <p role="status">Display pins are not connected yet.</p>
      : error && !space ? <p role="status">Could not load the display pin. <Button size="sm" onClick={() => void reload()}>Retry</Button></p>
      : !spaceId ? <p role="status">No Space is pinned to this display.</p>
      : !space ? <p role="status">The Space pinned to this display is unavailable.</p>
      : <>
        {error && <p role="status">Could not refresh the display pin. Showing the last saved Space.</p>}
        {panels?.length ? <div className="dash-display-grid" data-layout={layout} style={grid}>
          {panels.map((id, index) => <section className="dash-display-panel" aria-label={`Panel ${index + 1}`} style={{ gridArea: PANELS[index] }} key={index}>
            <DisplayPanel id={id} place={space.place_id} kiosk={kiosk} />
          </section>)}
        </div> : <p role="status">This Space has no panels to display.</p>}
      </>}
  </div>;
}
