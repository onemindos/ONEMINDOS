// SPDX-License-Identifier: Apache-2.0
// "Check my connection" (I26): the Network screen's one-button answer to "why is it slow". It asks the box to run
// ten probes to a public address (POST /v1/network/check, owner only) and shows each hop on the way and how much
// was lost at it. Nothing runs until the owner presses the button; the box changes nothing.
import { useState } from 'react';
import { OneMind, OneMindError, type MtrReport } from '@onemind/sdk';
import { Button, Card, StatusPill, Table, type Tone } from '@onemind/ui';

type Hop = MtrReport['hops'][number];

function lossTone(pct: number): Tone {
  return pct === 0 ? 'ok' : pct < 20 ? 'warn' : 'bad';
}

/** The plain sentence under the table: where the loss starts, or that the path is clean. */
export function verdict(r: MtrReport): string {
  const last = r.hops[r.hops.length - 1];
  if (!last) return '';
  if (last.loss_pct >= 100) return `${r.target} did not answer. Check the hops above: the first one that stops answering is where the connection breaks.`;
  if (last.loss_pct > 0) return `${last.loss_pct}% of the probes to ${r.target} were lost. That makes the connection feel slow.`;
  return `All probes to ${r.target} came back. The connection is clean from the box to there.`;
}

const ms = (v: number | null | undefined) => (v == null ? '' : `${v.toFixed(1)} ms`);

export function ConnectionCheck({ client }: { client: OneMind }) {
  const [target, setTarget] = useState('');
  const [busy, setBusy] = useState(false);
  const [report, setReport] = useState<MtrReport | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  async function run() {
    setBusy(true);
    setFailure(null);
    try {
      setReport(await client.network.check(target.trim() || undefined));
    } catch (e) {
      setReport(null);
      setFailure(e instanceof OneMindError ? e.message : 'The box could not be reached, so the check did not run.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card as="article" title="Check my connection">
      <p>Sends ten small test packets from the box to a public address and shows every stop on the way, and where any are lost. It takes about fifteen seconds and changes nothing.</p>
      <label>
        Check to (optional)
        <input value={target} onChange={(e) => setTarget(e.target.value)} placeholder="1.1.1.1 or example.com" maxLength={253} disabled={busy} />
      </label>
      <Button onClick={() => void run()} disabled={busy}>{busy ? 'Checking…' : 'Run the check'}</Button>
      {failure && <p className="om-note om-tone-warn" role="status">{failure}</p>}
      {report && !report.ok && <p className="om-note om-tone-warn" role="status">{report.message ?? 'The check could not run.'}</p>}
      {report?.ok && (
        <>
          <Table<Hop>
            caption="Connection hops"
            hideCaption
            rows={report.hops}
            rowKey={(h) => String(h.n)}
            empty="No hops reported."
            columns={[
              { key: 'n', header: 'Hop', render: (h) => h.n },
              { key: 'host', header: 'Address', render: (h) => (h.host === '???' ? 'No answer' : <code>{h.host}</code>) },
              { key: 'loss', header: 'Lost', render: (h) => <StatusPill tone={lossTone(h.loss_pct)} label={`${h.loss_pct}%`} /> },
              { key: 'avg', header: 'Average', render: (h) => ms(h.avg_ms) },
              { key: 'worst', header: 'Slowest', secondary: true, render: (h) => ms(h.worst_ms) },
            ]}
          />
          <p role="status">{verdict(report)}</p>
          {report.dropped > 0 && <p className="om-note om-tone-warn" role="note">{report.dropped} hop(s) were left out because the box reported something that did not check out.</p>}
        </>
      )}
    </Card>
  );
}
