// SPDX-License-Identifier: Apache-2.0
// How a machine has been doing: GET /v1/nodes/{node_id}/metrics?window=, one sample a minute kept for 24 hours.
// A dialog on the Nodes screen with a window picker; it shows the plain numbers (average and peak), never a guess.
import { useState } from 'react';
import { Button, Dialog } from '@onemind/ui';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { Load } from '../parts';
import { record, records } from '../records';

const WINDOWS = [['1h', 'Last hour'], ['6h', 'Last 6 hours'], ['24h', 'Last 24 hours']] as const;
const nums = (rows: Record<string, unknown>[], key: string) => rows.map((r) => r[key]).filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
const avg = (v: number[]) => v.reduce((a, b) => a + b, 0) / v.length;

function line(label: string, v: number[], unit: string, digits = 0): { label: string; text: string } {
  return { label, text: v.length === 0 ? 'Not reported' : `average ${avg(v).toFixed(digits)} ${unit}, peak ${Math.max(...v).toFixed(digits)} ${unit}` };
}

export function NodeMetrics({ nodeId, label }: { nodeId: string; label?: string }) {
  const { mock } = useSignedIn();
  const [open, setOpen] = useState(false);
  if (mock) return null; // demo data has no history
  return <>
    <Button size="sm" variant="ghost" onClick={() => setOpen(true)}>History</Button>
    <Dialog open={open} title={`How ${label ?? 'this machine'} has been doing`} onClose={() => setOpen(false)} actions={<Button onClick={() => setOpen(false)}>Close</Button>}>
      {open && <Body nodeId={nodeId} />}
    </Dialog>
  </>;
}

type Period = (typeof WINDOWS)[number][0];
function Body({ nodeId }: { nodeId: string }) {
  const [window, setWindow] = useState<Period>('1h');
  return <>
    <label>Period{' '}<select value={window} onChange={(e) => setWindow(e.target.value as Period)}>
      {WINDOWS.map(([id, text]) => <option key={id} value={id}>{text}</option>)}</select></label>
    <Readings key={window} nodeId={nodeId} window={window} />
  </>;
}

function Readings({ nodeId, window }: { nodeId: string; window: Period }) {
  const { token } = useSignedIn();
  const sdk = useGateway(token);
  const res = usePoll(async () => {
    const body = record(await viaSdk(() => sdk.call<unknown>({ method: 'GET', path: `/v1/nodes/${encodeURIComponent(nodeId)}/metrics?window=${window}` })));
    return records(body.samples);
  }, 60_000);
  return <>
    <Load res={res} what="Loading the history">{(rows) => {
      if (rows.length === 0) return <p>No readings yet for this period. A machine reports once a minute.</p>;
      const mem = rows.map((r) => (typeof r.mem_used_mb === 'number' && typeof r.mem_total_mb === 'number' && r.mem_total_mb > 0 ? (100 * r.mem_used_mb) / r.mem_total_mb : undefined)).filter((v): v is number => v !== undefined);
      const last = rows[rows.length - 1]!;
      const items = [line('Processor use', nums(rows, 'cpu_pct'), '%'), line('Memory use', mem, '%'), line('Temperature', nums(rows, 'temp_c'), '°C'), line('Load', nums(rows, 'load1'), '', 2)];
      return <>
        <dl className="om-facts">{items.map((i) => <div key={i.label}><dt>{i.label}</dt><dd>{i.text}</dd></div>)}
          <div><dt>Free disk now</dt><dd>{typeof last.disk_free_gb === 'number' ? `${last.disk_free_gb} GB` : 'Not reported'}</dd></div>
          <div><dt>Readings</dt><dd>{rows.length}</dd></div></dl>
        {last.on_battery === true && <p className="om-note om-tone-warn" role="status">This machine is running on battery.</p>}
      </>;
    }}</Load>
  </>;
}
