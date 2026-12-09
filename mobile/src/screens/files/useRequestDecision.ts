// SPDX-License-Identifier: Apache-2.0
// Decide one file request (approve or deny) the way the Approvals tab decides any request: the same challenge,
// passkey, approval key and D-046 password path (`decide`), sent to the Files routes. Nothing here approves itself.
import { useState } from 'react';
import type { OneMindApi } from '../../api/client';
import type { Action, ApproveBody, FileRequest } from '../../api/types';
import { approvalKeyNative } from '../../../modules/onemind-approval-key';
import { useApprovalKey } from '../../approvalKey/ApprovalKeySection';
import { decide, deepCheckFor, keyCovers, type Decision, type StepUp } from '../../lib/approvals';
import { platformPasskeys } from '../../lib/passkeys';
import { useDeepGate } from '../../lock/deepAction';
import { useSignedIn } from '../../session';

/** A file request carries what `decide` reads from an action. */
const asAction = (r: FileRequest) => r as unknown as Action;

export function useRequestDecision(onDone: () => Promise<void> | void) {
  const { api, features, me, connection, markForbidden } = useSignedIn();
  const hubUrl = connection.mode === 'live' ? connection.hubUrl : undefined;
  const key = useApprovalKey(approvalKeyNative, hubUrl);
  const gate = useDeepGate();
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState<string>();
  const [msg, setMsg] = useState<{ text: string; ok: boolean }>();
  // D-045/D-046: an account with no passkey, no authenticator and no approval key approves by typing its password.
  const passwordOnly = !!me?.session && (me?.passkeys ?? 0) === 0 && !me?.totp && !key.signer;
  const hasCredential = ((me?.passkeys ?? 0) > 0 && !!platformPasskeys()) || !!key.signer || passwordOnly;

  async function run(r: FileRequest, d: Decision) {
    if (busy) return;
    if (d === 'approve' && !hasCredential) return;
    const typed = d === 'approve' && passwordOnly ? password : undefined;
    if (d === 'approve' && passwordOnly && !typed) return;
    const ctx: StepUp = { features, passkeys: platformPasskeys(), ownerHasPasskey: true, hubUrl, approvalKey: key.signer };
    // The same API with the two decisions sent to the Files routes; the challenge route is the shared one.
    const filesApi = Object.assign(Object.create(api) as OneMindApi, {
      approveOptions: api.approveOptions.bind(api),
      approve: (id: string, body?: ApproveBody) => api.filesRequestApprove!(id, body) as unknown as Promise<Action>,
      deny: (id: string, reason?: string) => api.filesRequestDeny!(id, reason) as unknown as Promise<Action>,
    });
    setBusy(r.id);
    setMsg(undefined);
    try {
      const kind = d === 'approve' ? deepCheckFor(asAction(r), !!ctx.approvalKey && keyCovers(asAction(r))) : undefined;
      if (kind) {
        const ok = await gate.guard(kind, 'File request');
        if (!ok.ok) return setMsg({ text: ok.message, ok: false });
      }
      const out = await decide(filesApi, asAction(r), d, { ...ctx, ...(typed !== undefined ? { password: typed } : {}) });
      if (typed !== undefined) setPassword('');
      if (!out.ok && out.forbidden) markForbidden();
      setMsg({ text: out.message, ok: out.ok });
      await onDone();
    } finally {
      setBusy(undefined);
    }
  }
  return { passwordOnly, hasCredential, password, setPassword, busy, msg, setMsg, approve: (r: FileRequest) => run(r, 'approve'), deny: (r: FileRequest) => run(r, 'deny') };
}
