// SPDX-License-Identifier: Apache-2.0
// Opening one owner terminal session (G9): the mesh-only rule, the biometric unlock, the connection, and the
// audit reports before, after and when refused. The box's sshd decides who logs in (the key must be enrolled
// through an approved `ssh.key.add`); this only decides what the phone dials and keeps its own record.
import type { MeshView } from '../api/types';
import { uuidv4 } from '../lib/uuid';
import { getSshEngine, type SshSession } from './engine';
import type { SshKeyRecord } from './keyStore';
import { unlockKey } from './keyStore';

export const SSH_USER = 'admin';
export const SSH_PORT = 22;
const HOST_RE = /^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$/;

/**
 * The only address the terminal dials: the box's mesh name. A LAN name, an IP address or anything typed by hand
 * is never used, so the terminal cannot be pointed at the open internet.
 */
export function meshHost(mesh: MeshView | undefined): string | null {
  for (const n of mesh?.names?.mesh ?? []) {
    if (HOST_RE.test(n) && !/^[0-9.]+$/.test(n) && !n.includes(':')) return n;
  }
  return null;
}

export interface Reporter {
  reportSshSession(body: { event: 'opened' | 'closed' | 'refused'; fingerprint: string; host: string; detail?: string; idempotencyKey: string }): Promise<unknown>;
}

/** An audit report that fails never blocks or hides a session: the box's own sshd journal is the full record. */
async function report(api: Reporter, event: 'opened' | 'closed' | 'refused', rec: SshKeyRecord, host: string, detail?: string): Promise<void> {
  try {
    await api.reportSshSession({ event, fingerprint: rec.fingerprint, host, idempotencyKey: uuidv4(), ...(detail ? { detail: detail.slice(0, 200) } : {}) });
  } catch {
    /* see above */
  }
}

export class TerminalRefused extends Error {}

export async function openTerminal(api: Reporter, rec: SshKeyRecord, mesh: MeshView | undefined): Promise<SshSession> {
  const host = meshHost(mesh);
  if (!host) throw new TerminalRefused('The terminal only connects over your mesh, and this box has no mesh name yet. Join the mesh first.');
  const engine = getSshEngine();
  if (!engine) {
    await report(api, 'refused', rec, host, 'no SSH engine in this build');
    throw new TerminalRefused('This build of the app has no SSH engine yet, so it cannot open a terminal. Nothing was connected.');
  }
  const privateKey = await unlockKey();
  let session: SshSession;
  try {
    session = await engine.connect({ host, port: SSH_PORT, user: SSH_USER, privateKey });
  } catch (e) {
    await report(api, 'refused', rec, host, (e as Error).message);
    throw e;
  }
  await report(api, 'opened', rec, host, 'owner terminal');
  let ended = false;
  session.onClose((reason) => {
    if (ended) return;
    ended = true;
    void report(api, 'closed', rec, host, reason);
  });
  const close = session.close.bind(session);
  session.close = async () => {
    await close();
    if (!ended) {
      ended = true;
      await report(api, 'closed', rec, host, 'closed on the phone');
    }
  };
  return session;
}

const ANSI = /\u001b\[[0-9;?]*[ -/]*[@-~]|\u001b\][^\u0007]*\u0007|\u001b[()][A-Za-z0-9]|\r/g;
/** Plain text for the screen: this is a line terminal, not a full VT emulator, so colour and cursor codes are dropped. */
export function plain(text: string): string {
  return text.replace(ANSI, '');
}
