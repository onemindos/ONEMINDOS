// SPDX-License-Identifier: Apache-2.0
// The Terminal app (worklist #35). The shell lives only in the rescue console (`onemindd rescue`, port 7443), never in
// the gateway (SEC-TERM-01, D-014: no agent surface may hold a terminal), so this screen opens it there, in a new tab.
// The console asks for its own proofs: the box owner token, then a fresh passkey, or the account password while the
// account has no stronger factor (D-046), or the printed kit at the box.
import { Card, PageHeader } from '@onemind/ui';
import { useSignedIn } from '../session';
import { useShell } from '../shell/Shell';

export const RESCUE_PORT = '7443';
export const CLI_HINT = 'onemind login --hub http://127.0.0.1:8080 --username <your user name>';

/** The rescue console's terminal on the box this dashboard came from. */
export function rescueTerminalUrl(from: string): string {
  const url = new URL(from);
  url.protocol = 'https:';
  url.port = RESCUE_PORT;
  url.pathname = '/terminal';
  url.search = '';
  url.hash = '';
  return url.toString();
}

export function TerminalWindow() {
  const { role } = useShell();
  const { mock } = useSignedIn();
  if (role === undefined) return <p role="status">Checking your role…</p>;
  if (mock || role !== 'owner') return <p role="alert">Only the box owner can open a terminal on the box.</p>;
  return <TerminalPage />;
}

export function TerminalPage({ from = window.location.href }: { from?: string }) {
  const href = rescueTerminalUrl(from);
  return <section className="dash-stack">
    <PageHeader title="Terminal" />
    <p>The Terminal runs in the box&apos;s rescue console, a separate service that keeps working when the rest of OneMind
      is down. Agents and apps can never reach it.</p>
    <p><a className="om-btn om-btn-primary" href={href} target="_blank" rel="noopener noreferrer">Open the terminal</a></p>
    <Card>
      <ol>
        <li>The first time, turn it on at the box (on its screen or over SSH): <code>sudo onemindd rescue terminal enable</code>.
          Until then the console says the terminal is off.</li>
        <li>Your browser asks for the box owner token (any user name, the token as the password).</li>
        <li>Then confirm it is you: your passkey. While your account has no passkey or authenticator yet, your account
          password does it instead; once you add one, the console asks for that.</li>
        <li>The session closes after 10 quiet minutes and after an hour. Its start and end are recorded, never what you type.</li>
      </ol>
    </Card>
    <p className="om-hint">The onemind CLI is installed in that shell. Sign it in once with: <code>{CLI_HINT}</code></p>
    <p className="om-hint">Joined machines have their own way in: a VM&apos;s screen is under Machines (Open console), and a
      joined Linux machine is reachable with ssh over the mesh.</p>
  </section>;
}
