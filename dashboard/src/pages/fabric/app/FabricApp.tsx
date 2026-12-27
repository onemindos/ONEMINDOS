// SPDX-License-Identifier: Apache-2.0
// Fabric: one app for everything that belongs to this OneMind. A side list, and the part it shows beside it. The parts
// are the pages that were there before (Nodes, Machines, Devices, OneFleet, Control Hub, the event stream, the Engine
// card of Settings); this file only gives them one window, one name and one list.
import { useLayoutEffect, useRef, type ReactNode } from 'react';
import { Link, useLocation } from 'react-router';
import { Icon, PageHeader } from '@onemind/ui';
import { ProOnly } from '../../../shell/ProOnly';
import { useShell } from '../../../shell/Shell';
import { AppTab, Overview as Services } from '../../ControlHub';
import { DevicesScreen } from '../../devices/DevicesScreen';
import { Machines } from '../../Machines';
import { Nodes } from '../../Nodes';
import { Radios } from '../../nodes/Radios';
import { PhonesCard } from '../../PhonesCard';
import { SettingsEngine } from '../../SettingsEngine';
import { FabricScreen } from '../FabricScreen';
import { FabricAdd } from './FabricAdd';
import { FabricOverview } from './FabricOverview';
import { FabricThing } from './FabricThing';
import { mayOpen, PARTS, partPath, placeOf, type Part, type PartId } from './parts';
import './fabric-app.css';

const PAGES: Record<PartId, (pro: boolean) => ReactNode> = {
  overview: () => <FabricOverview />,
  computers: () => <Nodes />,
  'virtual-machines': () => <Machines />,
  phones: () => <PhonesCard />,
  devices: pro => <><DevicesScreen />{pro && <Radios />}</>,
  services: () => <Services />,
  messages: () => <SettingsEngine />,
  live: () => <FabricScreen />,
  logs: () => <AppTab kind="logs" />,
  secrets: () => <AppTab kind="secrets" />,
  add: () => <FabricAdd />,
};
/** The parts whose own page has no heading of its own. */
const LEDE: Partial<Record<PartId, string>> = {
  phones: 'Phones that joined, and what each one lends right now.',
  services: 'What runs, and on which computer. Each change files a request; nothing changes until an owner approves it.',
  messages: 'NATS carries every message between your computers. This is what it reports about itself.',
  logs: 'The last lines an app wrote.',
  secrets: 'What an app keeps secret. The values are never shown.',
};

export function FabricApp() {
  const { pathname, search } = useLocation();
  const { view, role } = useShell();
  const offered = PARTS.filter(part => mayOpen(part, view, role));
  const place = placeOf(pathname, search);
  // Fabric's own address opens the first part this person may see; any other address opens its part or says no.
  const part = pathname === '/fabric' && !offered.includes(place.part) ? offered[0] ?? place.part : place.part;
  const groups = [...new Set(offered.filter(p => !p.button).map(p => p.group))];
  const add = offered.find(p => p.button);
  const shown = place.thing ?? part.id;
  const root = useRef<HTMLDivElement>(null);
  // Another part starts at its heading, also when the list was scrolled down to choose it.
  useLayoutEffect(() => { root.current?.closest('.dsk-window-body, .spaces-panel-body')?.scrollTo?.(0, 0); }, [shown]);
  return <div className="fab" ref={root}>
    <nav className="fab-side" aria-label="Fabric">
      {add && <Link className="fab-add" to={partPath('add')} aria-current={part.id === 'add' ? 'page' : undefined}><Icon name="plus" size={16} />Add</Link>}
      {groups.map(group => <div key={group} className="fab-group">
        {group && <h2>{group}</h2>}
        <ul>{offered.filter(p => p.group === group && !p.button).map(p => <li key={p.id}>
          <Link to={partPath(p.id)} aria-current={p.id === part.id ? 'page' : undefined} title={p.label}><Icon name={p.icon} size={17} /><span>{p.label}</span></Link>
        </li>)}</ul>
      </div>)}
    </nav>
    <div className="fab-main dash-stack" key={shown}>
      <PartBody part={part} allowed={offered.includes(part)} pro={view === 'pro'} thing={part === place.part ? place.thing : undefined} />
    </div>
  </div>;
}

function PartBody({ part, allowed, pro, thing }: { part: Part; allowed: boolean; pro: boolean; thing?: string }) {
  if (!allowed) return part.pro ? <ProOnly title={part.label}>{null}</ProOnly> : <p className="om-note" role="status">{part.label} is not shown to you. Ask an owner if you need it.</p>;
  if (thing !== undefined) return <FabricThing id={thing} from={part} />;
  const lede = LEDE[part.id];
  return <>
    {lede && <PageHeader title={part.label} lede={lede} />}
    {PAGES[part.id](pro)}
  </>;
}
