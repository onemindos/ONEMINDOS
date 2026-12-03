// SPDX-License-Identifier: Apache-2.0
// The desktop builds itself around the setup (Atlas v1): the right pane is a small real-shaped desktop.
// Pieces arrive as steps complete, each from something the owner really did: the Spaces bar once the
// place is named (with the first Space when one is made), a Place widget once it has a position, an
// Approvals widget once apps are ticked, and the dock with its waiting apps and the paired phone.
// Nothing is invented: every label is the owner's own answer or a count of real requests.
// Drawn from props first, then animated once on arrival (opacity and transform only, 240 ms).
import { useEffect, useRef, type ReactNode } from 'react';
import { animate, useReducedMotion } from '../../motion';
import { formatLocation, type PlaceLocation } from './location';
import { SetupDock, type DockApp } from './SetupDock';

export interface SetupDesktopProps {
  /** The map window, in the middle. */
  children: ReactNode;
  boxName: string;
  /** Which pieces have been earned so far. */
  stage: { spaces: boolean; place: boolean; approvals: boolean; dock: boolean };
  placeName?: string;
  location?: PlaceLocation;
  space?: string;
  apps: DockApp[];
  phone?: boolean;
}

function Arrive({ on, className, children }: { on: boolean; className: string; children: ReactNode }) {
  const el = useRef<HTMLDivElement>(null);
  const reduced = useReducedMotion();
  const seen = useRef(on);
  useEffect(() => {
    if (!on || seen.current || !el.current) return;
    seen.current = true;
    const run = animate(el.current, [{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'none' }],
      { duration: 240, easing: 'cubic-bezier(.2,0,0,1)', fill: 'backwards' }, reduced);
    return () => run?.cancel();
  }, [on, reduced]);
  return on ? <div ref={el} className={className}>{children}</div> : null;
}

export function SetupDesktop({ children, boxName, stage, placeName, location, space, apps, phone = false }: SetupDesktopProps) {
  return (
    <div className="oms-desk" data-stage={Object.entries(stage).filter(([, v]) => v).map(([k]) => k).join(' ') || undefined}>
      <Arrive on={stage.spaces} className="oms-desk-spaces">
        <span className="oms-desk-chip oms-desk-chip-box">{boxName || 'Your box'}</span>
        <span className="oms-desk-chip" data-desk-space={space ? '' : undefined}>{space ?? 'No Space yet'}</span>
      </Arrive>
      <div className="oms-desk-window">{children}</div>
      <div className="oms-desk-widgets">
        <Arrive on={stage.place && !!location} className="oms-desk-widget" >
          <strong>{placeName?.trim() || 'Your place'}</strong>
          <span>{location ? formatLocation(location) : ''}</span>
        </Arrive>
        <Arrive on={stage.approvals && apps.length > 0} className="oms-desk-widget">
          <strong>Approvals</strong>
          <span>{apps.length} install {apps.length === 1 ? 'request' : 'requests'} waiting for you</span>
        </Arrive>
      </div>
      {stage.dock && <SetupDock apps={apps} phone={phone} />}
    </div>
  );
}
