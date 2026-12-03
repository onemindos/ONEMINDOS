// SPDX-License-Identifier: Apache-2.0
// Biometrics for deeper actions (TASKS-G founder note 12:35 PM ET). Approving a request, resuming Stop, Omni,
// revealing or rotating a Vault secret, adding a device to the mesh and any physical action each need a FRESH
// fingerprint or face check on this phone, asked at that moment. Nothing is remembered from an earlier unlock, so
// being unlocked is not being allowed. Where the hub asks for a passkey step-up the API client does that on top
// (api/client.ts), after this check. The screen-lock PIN never stands in unless the owner turned that on, and a
// phone with no fingerprint or face set up is told what to do, never let through.
// Voice, gestures and adaptive chips never reach this: they cannot approve or stop (ONEMIND-EXPERIENCE rule 4).
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { readSecret, saveSecret } from '../storage';
import { biometricsEnrolled, checkFresh, type CheckFailure } from './auth';

export type DeepAction = 'approve' | 'resume_stop' | 'omni' | 'vault_reveal' | 'vault_rotate' | 'mesh_device_add' | 'physical';

/**
 * What each deeper action is called on the prompt, and whether it asks for a strong (class-3) biometric.
 * Stopping is NOT here on purpose: Stop must always be one fast hold, never behind a check.
 */
export const DEEP_ACTIONS: Record<DeepAction, { prompt: string; strong: boolean }> = {
  approve: { prompt: 'Approve this request', strong: false },
  resume_stop: { prompt: 'Let agents work again', strong: false },
  omni: { prompt: 'Turn on Omni', strong: false },
  vault_reveal: { prompt: 'Show this secret', strong: true },
  vault_rotate: { prompt: 'Replace this secret', strong: true },
  mesh_device_add: { prompt: 'Add a device to your network', strong: false },
  // A person must be present at that moment, so the strongest check the phone offers.
  physical: { prompt: 'Approve a physical action', strong: true },
};

export type GateResult = { ok: true } | { ok: false; why: CheckFailure | 'no_biometrics'; message: string };

/** The plain words for a refusal; always says that nothing was done. */
export function gateMessage(why: CheckFailure | 'no_biometrics', what: string): string {
  switch (why) {
    case 'cancelled':
      return `Cancelled. ${what} did not happen.`;
    case 'lockout':
      return `Too many tries. Unlock the phone with your PIN once, then try again. ${what} did not happen.`;
    case 'no_biometrics':
    case 'not_enrolled':
      return `This phone has no fingerprint or face unlock set up, and OneMind asks for one here. Add it in the phone settings (or allow the phone PIN under Settings > Lock OneMind). ${what} did not happen.`;
    default:
      return `The phone could not confirm it is you. ${what} did not happen.`;
  }
}

export const PIN_KEY = 'onemind.deep-pin.v1';

export interface DeepGate {
  /** Ask for one fresh check for `kind`. `detail` (a request id, a secret name) goes under the prompt. */
  guard(kind: DeepAction, detail?: string): Promise<GateResult>;
  /** The owner's choice: let the screen-lock PIN stand in when there is no fingerprint or face. Off by default. */
  allowPin: boolean;
  setAllowPin(on: boolean): Promise<void>;
}

/** Outside a provider the strict default applies: biometrics only, no PIN. */
const STRICT: DeepGate = { guard: (kind, detail) => runGuard(kind, detail, false), allowPin: false, setAllowPin: async () => undefined };
const Ctx = createContext<DeepGate>(STRICT);

export async function runGuard(kind: DeepAction, detail: string | undefined, allowPin: boolean): Promise<GateResult> {
  const spec = DEEP_ACTIONS[kind];
  if (!allowPin && !(await biometricsEnrolled())) return { ok: false, why: 'no_biometrics', message: gateMessage('no_biometrics', spec.prompt) };
  const r = await checkFresh(spec.prompt, { allowPin, strong: spec.strong && !allowPin, description: detail });
  return r.ok ? r : { ok: false, why: r.why, message: gateMessage(r.why, spec.prompt) };
}

export function useDeepGate(): DeepGate {
  return useContext(Ctx);
}

export function DeepGateProvider({ children }: { children: ReactNode }) {
  const [allowPin, setAllow] = useState(false);
  useEffect(() => {
    let live = true;
    void readSecret(PIN_KEY).then((v) => live && setAllow(v === 'on'), () => undefined); // unreadable = the strict default
    return () => void (live = false);
  }, []);
  const setAllowPin = useCallback(async (on: boolean) => {
    await saveSecret(PIN_KEY, on ? 'on' : 'off');
    setAllow(on);
  }, []);
  const guard = useCallback((kind: DeepAction, detail?: string) => runGuard(kind, detail, allowPin), [allowPin]);
  const value = useMemo(() => ({ guard, allowPin, setAllowPin }), [guard, allowPin, setAllowPin]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
