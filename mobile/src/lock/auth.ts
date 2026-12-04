// SPDX-License-Identifier: Apache-2.0
// The phone's own unlock (face, fingerprint or the screen-lock PIN) through expo-local-authentication.
// It guards what this app shows and what a lock-screen Deny does; it never guards a stored token, so
// background photo backup and push keep working while the app is locked (issue #704).
import * as LocalAuthentication from 'expo-local-authentication';

let lastPrompt: Promise<boolean> = Promise.resolve(false);
const inflight = new Map<string | symbol, Promise<boolean>>();

/** True when the phone has a screen lock or biometrics set up, so Lock OneMind can be turned on. */
export async function lockAvailable(): Promise<boolean> {
  try {
    return (await LocalAuthentication.getEnrolledLevelAsync()) > LocalAuthentication.SecurityLevel.NONE;
  } catch {
    return false;
  }
}

/**
 * Ask the person to unlock. The same question asked twice at once shares one prompt. A different
 * question (a lock-screen Deny arriving while "Unlock OneMind" is on screen) waits for that prompt
 * and then asks its own, so a Deny is never confirmed by an answer to another question.
 */
export function authenticate(
  promptMessage: string,
  key: string | symbol = promptMessage,
  promptDescription?: string,
): Promise<boolean> {
  const existing = inflight.get(key);
  if (existing) return existing;
  const result = lastPrompt
    .then(() => LocalAuthentication.authenticateAsync({ promptMessage, promptDescription, cancelLabel: 'Cancel' }))
    .then((r) => r.success)
    .catch(() => false)
    .finally(() => inflight.delete(key));
  inflight.set(key, result);
  lastPrompt = result;
  return result;
}

export type CheckFailure = 'cancelled' | 'not_enrolled' | 'lockout' | 'failed';
export type CheckResult = { ok: true } | { ok: false; why: CheckFailure };

/** True when the phone has a fingerprint or face set up (a screen-lock PIN alone does not count). */
export async function biometricsEnrolled(): Promise<boolean> {
  try {
    return (await LocalAuthentication.getEnrolledLevelAsync()) >= LocalAuthentication.SecurityLevel.BIOMETRIC_WEAK;
  } catch {
    return false;
  }
}

/**
 * One fresh check for a deeper action: nothing is remembered from an earlier unlock. `strong` asks Android for a
 * class-3 biometric (the kind that can unlock keys); `allowPin` lets the phone's screen-lock PIN stand in, and only
 * the owner's own choice turns that on. It queues behind any prompt already on screen, like `authenticate`.
 */
export function checkFresh(
  promptMessage: string,
  o: { allowPin: boolean; strong: boolean; description?: string },
): Promise<CheckResult> {
  const result = lastPrompt
    .then(() =>
      LocalAuthentication.authenticateAsync({
        promptMessage,
        promptDescription: o.description,
        cancelLabel: 'Cancel',
        disableDeviceFallback: !o.allowPin,
        ...(o.strong ? { biometricsSecurityLevel: 'strong' as const } : {}),
      }),
    )
    .then((r): CheckResult => {
      if (r.success) return { ok: true };
      const e = r.error;
      return { ok: false, why: e === 'not_enrolled' || e === 'passcode_not_set' ? 'not_enrolled' : e === 'lockout' ? 'lockout' : e === 'user_cancel' || e === 'app_cancel' || e === 'system_cancel' || e === 'user_fallback' ? 'cancelled' : 'failed' };
    })
    .catch((): CheckResult => ({ ok: false, why: 'failed' }));
  lastPrompt = result.then((r) => r.ok);
  return result;
}
