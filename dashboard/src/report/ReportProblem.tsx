// SPDX-License-Identifier: Apache-2.0
// Report a problem: a small button on every signed-in page (owner only). The owner types one line; the report also
// carries the page they were on, their last dashboard actions (actionRing.ts), a picture of the dashboard view
// (snapshot.ts) and, added by the hub, its own recent log lines and errors. Everything is redacted in the browser
// and again on the hub, and the report is kept in the owner's inbox on the hub (POST /v1/system/reports); nothing
// is sent anywhere else. "Earlier reports" reads that inbox back (GET /v1/system/reports and /{id}).
import { useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router';
import type { components } from '@onemind/sdk';
import { Button, Dialog, useToast } from '@onemind/ui';
import { useGateway, viaSdk } from '../lib/gateway';
import { useSignedIn } from '../session';
import { actions, watchActions } from './actionRing';
import { redactText } from './redact';
import { captureView } from './snapshot';

type Filed = components['schemas']['ReportSummary'];
type Inbox = components['schemas']['ReportList'];
type Full = components['schemas']['Report'];
export const MAX_SUMMARY = 500;

/** Starts the action ring and records each route change; mounted once per signed-in session. */
export function useActionRecorder(): void {
  const location = useLocation();
  useEffect(() => {
    actions.clear();
    return watchActions(actions);
  }, []);
  useEffect(() => { actions.record('navigate', `${location.pathname}${location.search}`); }, [location.pathname, location.search]);
}

function newKey(): string {
  return typeof crypto !== 'undefined' && 'randomUUID' in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`;
}

export function ReportProblem() {
  const { principal, mock, token } = useSignedIn();
  useActionRecorder();
  const location = useLocation();
  const api = useGateway(token);
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [line, setLine] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [inbox, setInbox] = useState<Inbox | null>(null);
  const [shown, setShown] = useState<Full | null>(null);
  const shot = useRef<Promise<string | null> | null>(null);
  const key = useRef('');
  const input = useRef<HTMLInputElement>(null);
  if (mock || principal?.role !== 'owner') return null;

  function start() {
    shot.current = captureView(document); // drawn before the dialog opens, so it shows the page as it was
    key.current = newKey();
    setLine('');
    setError('');
    setInbox(null);
    setShown(null);
    setOpen(true);
  }

  async function send() {
    const summary = line.trim();
    if (!summary || busy) return;
    setBusy(true);
    setError('');
    try {
      const screenshot = (await shot.current) ?? null;
      const body: components['schemas']['ReportFile'] = {
        summary: redactText(summary).slice(0, MAX_SUMMARY),
        route: redactText(`${location.pathname}${location.search}`).slice(0, 512),
        actions: actions.list(),
        screenshot,
        viewport: `${window.innerWidth}x${window.innerHeight}`,
        user_agent: navigator.userAgent.slice(0, 300),
      };
      const filed = await viaSdk(() => api.call<Filed>({ method: 'POST', path: '/v1/system/reports', body, headers: { 'Idempotency-Key': key.current } }));
      setOpen(false);
      toast.show({ tone: 'ok', title: 'Report saved on your hub', body: `Kept in your reports inbox (${filed.id}). Nothing was sent anywhere else.` });
    } catch (e) {
      setError(e instanceof Error ? e.message : 'The report could not be saved.');
    } finally {
      setBusy(false);
    }
  }

  async function showInbox() {
    setError('');
    try {
      setInbox(await viaSdk(() => api.call<Inbox>({ method: 'GET', path: '/v1/system/reports' })));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'The reports could not be read.');
    }
  }

  async function showOne(id: string) {
    try {
      setShown(await viaSdk(() => api.call<Full>({ method: 'GET', path: `/v1/system/reports/${encodeURIComponent(id)}` })));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'The report could not be read.');
    }
  }

  return (
    <>
      <button type="button" className="dash-report-btn" data-report-ui onClick={start} aria-label="Report a problem" title="Report a problem">
        <span aria-hidden="true">!</span>
        <span className="dash-report-label">Report a problem</span>
      </button>
      <Dialog open={open} onClose={() => setOpen(false)} title="Report a problem" initialFocus={input}
        description="Say in one line what went wrong. The report also keeps this page's address, your last few clicks here, a picture of this view with form contents blanked, and the hub's recent errors. Secrets and codes are removed. It stays on your hub."
        actions={<>
          <Button variant="ghost" onClick={() => void showInbox()}>Earlier reports</Button>
          <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
          <Button variant="primary" busy={busy} disabled={!line.trim()} onClick={() => void send()}>Save report</Button>
        </>}>
        <div data-report-ui className="dash-report">
          <form onSubmit={(e) => { e.preventDefault(); void send(); }}>
            <label htmlFor="dash-report-line">What went wrong?</label>
            <input id="dash-report-line" ref={input} type="text" maxLength={MAX_SUMMARY} value={line} autoComplete="off"
              onChange={(e) => setLine(e.target.value.replace(/[\r\n]+/g, ' '))} />
          </form>
          {error && <p role="alert" className="dash-report-error">{error}</p>}
          {inbox && (
            <section aria-label="Earlier reports">
              {inbox.reports.length === 0 ? <p>No reports yet.</p> : (
                <ul className="dash-report-list">
                  {inbox.reports.map((r) => (
                    <li key={r.id}>
                      <button type="button" className="om-link" onClick={() => void showOne(r.id)}>{r.summary}</button>
                      <span className="dash-report-meta"> {new Date(r.created_at).toLocaleString()} · {r.route} · {r.errors} hub errors</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}
          {shown && (
            <section aria-label={`Report ${shown.id}`} className="dash-report-full">
              <p><b>{shown.summary}</b> on {shown.route}</p>
              {shown.screenshot && <img src={shown.screenshot} alt="The dashboard view when the report was made" />}
              <p>Last actions</p>
              <ol>{shown.actions.map((a, i) => <li key={i}>{a.kind}: {a.target}</li>)}</ol>
              <p>Hub errors</p>
              <ol>{shown.hub.errors.map((e, i) => <li key={i}><code>{e.at} {e.level} {e.logger}: {e.message}</code></li>)}</ol>
            </section>
          )}
        </div>
      </Dialog>
    </>
  );
}
