// SPDX-License-Identifier: Apache-2.0
// Settings > Agents: the agent kill switch (CORE-SEC-6, #159), GET/PUT /v1/agents/kill-switch.
// Everyone signed in sees whether AI agents are stopped; only the owner gets the button. The
// gateway is the boundary (it refuses anyone else, and refuses every agent while the switch is
// on); the page only avoids offering what would be refused.
import { useEffect, useRef, useState } from 'react';
import { Button, Card, Dialog, StatusPill } from '@onemind/ui';
import { STOP_NOT_TAKEN, agentKillSwitch, isResumeVerificationCancelled, resumeCancelledMessage, stopAllAgents } from '../data/agentStop';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { useShell } from '../shell/Shell';
import { Load, TextField, useRun } from './parts';
import { useGateway } from '../lib/gateway';

export function AgentStop() {
  const { token, mock } = useSignedIn();
  const { role } = useShell(); // a real hub's session has no principal; the role comes from GET /v1/me
  if (mock) return null; // demo mode has no gateway to stop agents on
  return <LiveAgentStop token={token} owner={role === 'owner'} roleKnown={role !== undefined} />;
}

function LiveAgentStop({ token, owner, roleKnown }: { token: string; owner: boolean; roleKnown: boolean }) {
  const sdk = useGateway(token);
  const state = usePoll(() => agentKillSwitch(sdk, 'GET'), 15_000);
  const run = useRun();
  const [confirm, setConfirm] = useState<boolean>();
  const [reason, setReason] = useState('');
  const [refused, setRefused] = useState(false); // the box did not confirm the last press of Stop
  const [resumeCancelled, setResumeCancelled] = useState(false);
  const resumeInFlight = useRef(false);
  const ask = (on: boolean | undefined) => { setRefused(false); setResumeCancelled(false); setConfirm(on); };
  const done = async () => {
    ask(undefined);
    setReason('');
    await state.reload();
  };
  const stop = async () => {
    setRefused(false);
    try {
      await stopAllAgents(sdk, reason.trim());
    } catch {
      setRefused(true); // said in the dialog, where the person pressed; the button stays ready
      void state.reload();
      return;
    }
    await done();
  };
  const resume = async () => {
    if (resumeInFlight.current) return;
    resumeInFlight.current = true;
    try {
      await run(async () => {
        try {
          await agentKillSwitch(sdk, 'PUT', { on: false, ...(reason.trim() ? { reason: reason.trim() } : {}) });
        } catch (error) {
          if (!isResumeVerificationCancelled(error)) throw error;
          await done();
          setResumeCancelled(true);
          return;
        }
        await done();
      }, 'Resume AI agents');
    } finally {
      resumeInFlight.current = false;
    }
  };
  // An answer can get lost after the box did stop the agents: once the box says so itself, there is nothing left to ask.
  const stoppedAfterAll = refused && state.data?.on === true;
  useEffect(() => {
    if (!stoppedAfterAll) return;
    setRefused(false);
    setConfirm(undefined);
  }, [stoppedAfterAll]);

  return (
    <Card title="Agent kill switch" as="article">
      <Load res={state} what="Loading the agent kill switch">
        {(s) => (
          <>
            <p>
              {s.on ? <StatusPill tone="bad" label="All agents stopped" /> : <StatusPill tone="ok" label="Agents running" />}{' '}
              {s.on
                ? 'The hub refuses every request from an AI agent, and nothing an agent asked for can be approved, until the owner resumes them.'
                : 'Stopping refuses every AI agent at once. People keep working. The box checks who the owner is before resuming AI.'}
            </p>
            {s.changed_by && (
              <p className="om-hint">
                Last changed by {s.changed_by.id}{s.changed_at ? ` at ${s.changed_at}` : ''}{s.reason ? `: ${s.reason}` : ''}
              </p>
            )}
            {owner ? (
              <Button variant={s.on ? 'primary' : 'danger'} onClick={() => ask(!s.on)}>
                {s.on ? 'Resume AI agents' : 'Stop all AI agents'}
              </Button>
            ) : (
              roleKnown ? <p className="om-hint">Only the owner can stop or resume agents.</p> : null
            )}
          </>
        )}
      </Load>
      {resumeCancelled && <p role="status">{resumeCancelledMessage(state.error ? undefined : state.data?.on)}</p>}
      <Dialog
        role="alertdialog"
        open={confirm !== undefined}
        onClose={() => ask(undefined)}
        title={confirm ? 'Stop all AI agents?' : 'Resume AI agents?'}
        description={confirm ? 'Every AI agent is refused until you resume them. This is written to the audit record.' : 'The box checks who you are before AI agents can ask again. Anything they ask still waits for your approval. This is written to the audit record.'}
        actions={
          <>
            <Button variant="ghost" onClick={() => ask(undefined)}>Cancel</Button>
            <Button variant={confirm ? 'danger' : 'primary'} onClick={() => { if (confirm) void stop(); else void resume(); }}>{confirm ? 'Stop agents' : 'Resume agents'}</Button>
          </>
        }
      >
        {refused && <p role="alert">{STOP_NOT_TAKEN}</p>}
        <TextField id="kill-switch-reason" label="Reason (for the audit record)" value={reason} onChange={setReason} />
      </Dialog>
    </Card>
  );
}
