// SPDX-License-Identifier: Apache-2.0
// Troubleshoot > Pause installed apps: the owner switches the installed apps off as a group to look for the one that
// causes trouble, and later lifts exactly that hold. It uses the same scoped Stop as the Stop page (/v1/stop, C9): no
// new route or right. Before each change the page reads the account, the apps and the Stops again and refuses when
// anything differs from what the owner reviewed. The hub asks for a fresh identity check bound to the one hold.
import { useEffect, useRef, useState } from 'react';
import { uuid4, type OneMind } from '@onemind/sdk';
import { Button, Card, Dialog, StatusPill } from '@onemind/ui';
import { Link } from 'react-router';
import { ApiError } from '../../api/types';
import { isResumeVerificationCancelled } from '../../data/agentStop';
import { formatDate } from '../../i18n';
import { sessionLapsed, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { keyErrorText } from '../../lib/keyErrors';
import { useSignedIn } from '../../session';
import { href } from '../../shell/routes';
import { useStopControls } from '../../shell/stop/StopControls';
import {
  approvalHeld, assertUnchanged, counted, eligible, excluded, failed, holdOf, isGroup, isNamedApp, isWide, pauseBlocked, readSnapshot, unknown,
  type Hold, type Review, type Snapshot,
} from './pauseAppsState';

const when = (time: string | number) => formatDate(time, { dateStyle: 'medium', timeStyle: 'short' });
const HOLD_MS = 60_000; // switching every app off or on, and reading each one back, takes the hub a while

/** The hub's sentence without the code in front of it. */
const plain = (message: string) => message.replace(/^Error: /, '').replace(/^(HTTP \d+ )?[a-z_]+: /, '');

function problem(error: ApiError): string {
  if (error.code === 'permission_denied') return 'The hub refused: only the owner can see or change this.';
  if (error.code === 'network') return 'The hub does not answer.';
  return `The state of the apps is unknown. ${plain(error.message)}`;
}

/** 4xx is a clear no. After anything else the hub may still have taken the change. */
const refusedByHub = (error: unknown) => error instanceof ApiError && error.status >= 400 && error.status < 500;
const why = (error: unknown) => plain(keyErrorText(error)).replace(/[.\s]*$/, '.');

export function PauseApps({ client, onOpenLogs }: { client: OneMind; onOpenLogs: () => void }) {
  const { principal, signOut } = useSignedIn();
  const res = usePoll(() => readSnapshot(client), 15_000);
  const [review, setReview] = useState<Review>();
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<string>();
  const inFlight = useRef(false);
  const alive = useRef(true);
  const said = useRef<HTMLParagraphElement>(null);
  /**
   * Kept while the hub has not answered a pause: the same key again can never make a second hold. It is used up once the
   * hub answers or lists a group pause: from then on the hub gives that same Stop back for it, also after its Resume.
   */
  const pauseKey = useRef<string | undefined>(undefined);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  // The button that was pressed is disabled or gone by now: a keyboard goes on from the answer.
  useEffect(() => { if (result && document.activeElement === document.body) said.current?.focus(); }, [result]);

  const now = res.data;
  useEffect(() => { if (now?.holds.some(isGroup)) pauseKey.current = undefined; }, [now]);
  /** The Stop page exists on the Spaces desktop only; elsewhere the shell sends its address to the home page. */
  const stopPage = useStopControls() !== null;
  const otherAccount = !!now && !!principal && now.account.id !== principal.id;
  const current = !!now && !res.error && !otherAccount && now.account.owner;
  const denied = res.error?.code === 'permission_denied';
  const readBack = () => readSnapshot(client, true).catch(() => undefined);

  async function pause(): Promise<string> {
    const key = pauseKey.current ??= uuid4();
    try {
      const answer = await viaSdk(() => client.call<unknown>({
        method: 'POST', path: '/v1/stop', timeoutMs: HOLD_MS, headers: { 'Idempotency-Key': key },
        body: { scope: { kind: 'category', id: 'apps' }, level: 'pause', duration: 'until_resumed' },
      }));
      const made = holdOf(answer); // an answer nobody can read settles nothing: the key stays
      pauseKey.current = undefined;
      if (isGroup(made) && !made.active) return 'Not paused: the hub answered with an earlier pause of yours, and that one already ended. Pause again if you still want to.';
      if (!made.active || !isGroup(made)) throw new Error('The hub did not confirm a pause of the installed apps.');
      const after = await readBack();
      if (!after?.holds.some(hold => hold.id === made.id)) return 'Not confirmed: the hub took the pause, but reading it back did not show it. Check again.';
      const { apps, confirmed } = counted(made);
      return `Pause active. The hub confirmed ${confirmed} of ${apps.length} apps as switched off.`;
    } catch (error) {
      if (sessionLapsed(error)) signOut();
      if (refusedByHub(error)) { pauseKey.current = undefined; return `Not paused: ${why(error)}`; }
      const after = await readBack();
      const active = after?.holds.some(isGroup);
      if (active) pauseKey.current = undefined;
      return `Not confirmed: ${why(error)} ${active ? 'The hub lists a group pause now. Review it below.' : 'The pause may still take effect. Check again.'}`;
    }
  }

  async function resume(hold: Hold, before: Snapshot): Promise<string> {
    let refusal: unknown;
    try {
      const answer = holdOf(await viaSdk(() => client.call<unknown>({
        method: 'DELETE', path: `/v1/stop/${encodeURIComponent(hold.id)}`, timeoutMs: HOLD_MS, headers: { 'Idempotency-Key': uuid4() },
      })));
      if (answer.id !== hold.id || answer.active) throw new Error('The hub did not confirm that this pause ended.');
    } catch (error) {
      if (sessionLapsed(error)) signOut();
      refusal = error;
    }
    const after = await readBack();
    const ended = after && !after.holds.some(one => one.id === hold.id);
    if (refusal) {
      const state = !after ? 'The state of the pause is unknown.' : ended ? 'The hub no longer lists this pause.' : 'The pause is still active.';
      if (isResumeVerificationCancelled(refusal)) return `Resume cancelled. ${state}`;
      // The hub works app by app: once it began (409, or no clear answer) it can stop halfway and keep the pause.
      const begun = !refusedByHub(refusal) || (refusal instanceof ApiError && refusal.status === 409);
      return `Resume not confirmed: ${why(refusal)} ${state}${begun && !ended ? ' Some apps may already run again.' : ''}`;
    }
    if (!ended) return 'Not confirmed: the hub ended the pause, but reading it back did not show that. Check again.';
    const lost = before.holds.filter(one => one.id !== hold.id && !after.holds.some(other => other.id === one.id));
    return `This pause ended. The hub does not say here whether the apps work: check each one.${lost.length ? ' Another Stop ended at the same time. Check which apps run now.' : ''}`;
  }

  async function change(reviewed: Review) {
    if (inFlight.current) return;
    inFlight.current = true;
    setReview(undefined);
    setResult(undefined);
    setBusy(true);
    let answer: string | undefined;
    try {
      const latest = await readSnapshot(client, true);
      assertUnchanged(reviewed, latest);
      if (!alive.current) return; // another account or page took over while the hub was asked: send nothing
      answer = reviewed.kind === 'pause' ? await pause() : await resume(reviewed.hold, latest);
    } catch (error) {
      if (sessionLapsed(error)) signOut();
      answer = `Nothing was sent. ${why(error)}`;
    } finally {
      await res.reload();
      inFlight.current = false;
      setBusy(false);
      setResult(answer);
    }
  }

  const groups = now?.holds.filter(isGroup) ?? [];
  const named = now?.holds.filter(isNamedApp) ?? [];
  const blocked = now && pauseBlocked(now);
  const nameOf = (id: string | null) => now?.apps.find(app => app.id === id)?.name ?? id ?? '';

  return <Card title="Pause installed apps" variant={now && !current ? 'stale' : 'default'}>
    <p>Switch the installed apps off to find out whether one of them causes the trouble. This works after sign-in only. It is not a safe mode, and it does not show that the box is healthy.</p>
    <p>It does not touch OneMind’s built-in apps, desktop programs, virtual machines or the separate browser that AI agents use. An AI agent installed as an app is paused like any other app. While the pause is active, approvals for app changes wait.</p>
    <p>Pausing an installed browser app, such as Firefox or Chromium, can close its open windows for everyone, and work in them may be lost. Ask people to save first.</p>
    <p>Read the logs first. The hub masks common secrets; check the lines yourself before you share them.{' '}
      <Button size="sm" variant="ghost" disabled={busy} onClick={onOpenLogs}>Open masked system logs</Button></p>

    <p ref={said} role="status" tabIndex={-1}>{busy ? 'Waiting for the hub…' : result}</p>
    {!now && !res.error && <p>Checking the hub…</p>}
    {res.error ? <p>{problem(res.error)}{now && !denied && res.fetchedAt !== undefined && ` Below is the answer from ${when(res.fetchedAt)}. It may be out of date.`} You cannot pause or resume from here until the hub answers.</p>
      : otherAccount ? <p>Another account is signed in now. Reload this page.</p>
      : now && !now.account.owner && <p>Only the owner can pause or resume the apps.</p>}
    <p><Button size="sm" variant="ghost" disabled={busy} onClick={() => void res.reload()}>Check app state again</Button></p>

    {now && !denied && !otherAccount && now.account.owner && <>
      {failed(now).length > 0 && <section aria-label="Failed apps">
        <h3>Failed apps</h3>
        <p>A failed app is never stopped from here. Ask for its Stop on its own page, then approve it in <Link to={href.approvals}>Approvals</Link>. Start brings it back later. If that Stop fails, the app stays failed: ask for Stop again, or remove the app, on its own page. Until then the group pause stays off.</p>
        <ul>{failed(now).map(app => <li key={app.id}>
          <Link to={href.manage(app.id)}>Review Stop for {app.name}</Link>
          {approvalHeld(now, app.id) && ' An active Stop holds its approval. Resume that Stop first.'}
        </li>)}</ul>
      </section>}

      {groups.map(hold => {
        const { apps, confirmed, open } = counted(hold);
        const missed = eligible(now).filter(app => !apps.some(target => target.id === app.id));
        return <section key={hold.id} aria-label={`Group pause from ${when(hold.created_at)}`}>
          <h3>Group pause from {when(hold.created_at)}</h3>
          <StatusPill dot={false} tone={apps.length > 0 && open.length === 0 ? 'info' : 'warn'}
            label={apps.length ? `${confirmed} of ${apps.length} apps confirmed off` : 'No app confirmed'} />
          <p>{hold.expires_at ? `Set to end ${when(hold.expires_at)}. Apps that were switched off stay off until you resume.` : 'Active until you resume.'} The count is from when the pause began, not a live check.</p>
          {open.length > 0 && <><p>Not confirmed:</p><ul>{open.map(target => <li key={`${target.kind}:${target.id}`}>{target.kind === 'app' ? nameOf(target.id) : `${target.kind} ${target.id}`}: {target.detail}</li>)}</ul></>}
          {missed.length > 0 && <p>Installed, but not part of this pause: {missed.map(app => app.name).join(', ')}.</p>}
          <Button variant="secondary" disabled={!current || busy} aria-label={`Resume the group pause from ${when(hold.created_at)}`}
            onClick={() => setReview({ kind: 'resume', seen: now, hold })}>Resume</Button>
        </section>;
      })}

      {named.length > 0 && <p>Stopped by name: {named.map(hold => nameOf(hold.of)).join(', ')}. Resuming the group pause does not release these. {stopPage ? <><Link to="/stop">Review them on the Stop page</Link>.</> : 'Switch to the Spaces desktop to review them on its Stop page.'}</p>}
      {now.holds.some(isWide) && <p>A Stop of everything is active. {stopPage ? <><Link to="/stop">Review it on the Stop page</Link>.</> : 'Switch to the Spaces desktop to review it on its Stop page.'}</p>}

      {now.cutOff && <p>The hub lists only its latest 100 Stops. An older one that is still active may be missing here.</p>}

      {excluded(now).length > 0 && <section aria-label="Apps left out">
        <h3>Apps left out</h3>
        {unknown(now).length > 0 && <p>Stop an app in an unknown state before the group pause: ask for its Stop on its own page, then approve it in <Link to={href.approvals}>Approvals</Link>. The group pause would skip it and then hold that approval. If that Stop fails, the app shows as failed: ask for Stop again, or remove the app, on its own page.</p>}
        <ul>{excluded(now).map(({ app, why: reason }) => <li key={app.id}>{app.name}: {reason}{app.status === 'unknown' && <>
          {' '}<Link to={href.manage(app.id)}>Review Stop for {app.name}</Link>
          {approvalHeld(now, app.id) && ' An active Stop holds its approval. Resume that Stop first.'}
        </>}</li>)}</ul>
      </section>}

      {groups.length === 0 && <>
        <p id="pause-apps-state">{blocked ?? `${eligible(now).length} installed ${eligible(now).length === 1 ? 'app' : 'apps'} can be paused.`}</p>
        <Button variant="danger" disabled={!current || busy || !!blocked} aria-describedby="pause-apps-state"
          onClick={() => setReview({ kind: 'pause', seen: now })}>Pause installed apps</Button>
      </>}
    </>}

    <Dialog open={!!review} role="alertdialog" onClose={() => setReview(undefined)}
      title={review?.kind === 'resume' ? 'Resume this group pause?' : 'Pause these apps?'}
      description={review?.kind === 'resume'
        ? `Only the pause from ${when(review.hold.created_at)} ends. The hub checks who you are, then asks for the saved number of copies of each app. It refuses if an app was replaced since. Resume does not show that an app works.`
        : 'The hub switches these apps off until you resume. People using them lose access. For an installed browser app, open windows can close for everyone. Unsaved work may be lost. The hub also takes installed apps its catalogue no longer lists; a failed or busy one of those is not shown here and may keep running.'}
      actions={<>
        <Button variant="ghost" onClick={() => setReview(undefined)}>Cancel</Button>
        {review && <Button variant={review.kind === 'pause' ? 'danger' : 'primary'} onClick={() => void change(review)}>
          {review.kind === 'pause' ? 'Pause apps' : 'Verify and resume'}
        </Button>}
      </>}>
      {review?.kind === 'pause' && <>
        <ul>{eligible(review.seen).map(app => <li key={app.id}>{app.name}</li>)}</ul>
        {unknown(review.seen).length > 0 && <p>State unknown, so not paused: {unknown(review.seen).map(app => app.name).join(', ')}. Cancel and stop {unknown(review.seen).length === 1 ? 'it' : 'them'} first: this pause would hold that approval.</p>}
      </>}
      {review?.kind === 'resume' && <>
        <ul>{counted(review.hold).apps.map(target => <li key={target.id}>{nameOf(target.id)}</li>)}</ul>
        {review.seen.holds.some(hold => hold.id !== review.hold.id && (isNamedApp(hold) || isGroup(hold) || isWide(hold))) &&
          <p>Other Stops stay active and keep their apps off{named.length > 0 && `: ${named.map(hold => nameOf(hold.of)).join(', ')}`}.</p>}
      </>}
    </Dialog>
  </Card>;
}
