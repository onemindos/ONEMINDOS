// SPDX-License-Identifier: Apache-2.0
// The phone's terminal key (G9). The private half is one secure-store item that needs the phone's
// biometrics to read (`requireAuthentication`: iOS Keychain access control, Android Keystore auth-bound key);
// it is never copied anywhere else and never sent to the hub. What the app may show without a prompt (the
// public line, the fingerprint, the label, the request it filed) is a separate public record.
import * as Crypto from 'expo-crypto';
import * as LocalAuthentication from 'expo-local-authentication';
import * as SecureStore from 'expo-secure-store';
import { deleteSecret, loadSecret, saveSecret } from '../storage';
import { fingerprint, keyFromSeed, privateKeyText, publicLine, type PhoneKey } from './openssh';

const SECRET = 'onemind.ssh.private.v1';
const PUBLIC = 'onemind.ssh.public.v1';
const LOCKED: SecureStore.SecureStoreOptions = {
  requireAuthentication: true,
  authenticationPrompt: 'Unlock your OneMind terminal key',
  // Only while the phone is unlocked, never restored onto another phone or synced.
  keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
};

export type KeyFailure = 'no_biometric' | 'cancelled' | 'missing' | 'failed';
export class SshKeyError extends Error {
  constructor(
    readonly kind: KeyFailure,
    message: string,
  ) {
    super(message);
    this.name = 'SshKeyError';
  }
}

/** What the person reads when the key could not be made or opened. */
export function keyMessage(e: SshKeyError): string {
  switch (e.kind) {
    case 'no_biometric':
      return 'This phone has no fingerprint or face unlock set up. Add one in the phone settings first; the terminal key is locked behind it.';
    case 'cancelled':
      return 'Cancelled. The terminal key stayed locked.';
    case 'missing':
      return 'The terminal key is gone from this phone (a new fingerprint or face can remove it). Make a new one and ask your box to trust it.';
    default:
      return `The terminal key could not be used: ${e.message}`;
  }
}

/** What this phone remembers about its key on one hub: public facts only. */
export interface SshKeyRecord {
  hubUrl: string;
  line: string;
  fingerprint: string;
  label: string;
  /** The `ssh.key.add` request filed for it, so the screen can follow its approval. */
  actionId?: string;
}

export async function loadRecord(hubUrl: string): Promise<SshKeyRecord | null> {
  const raw = await loadSecret(PUBLIC);
  if (!raw) return null;
  try {
    const r = JSON.parse(raw) as Partial<SshKeyRecord>;
    if (r.hubUrl === hubUrl && typeof r.line === 'string' && typeof r.fingerprint === 'string' && typeof r.label === 'string')
      return r as SshKeyRecord;
  } catch {
    /* corrupt: treat as no key */
  }
  return null;
}

export async function saveRecord(r: SshKeyRecord): Promise<void> {
  await saveSecret(PUBLIC, JSON.stringify(r));
}

async function needBiometric(): Promise<void> {
  // A fingerprint or face, not just a PIN: the terminal key is meant to need the person, not only the phone.
  const level = await LocalAuthentication.getEnrolledLevelAsync();
  if (level < LocalAuthentication.SecurityLevel.BIOMETRIC_WEAK) throw new SshKeyError('no_biometric', 'no biometrics enrolled');
}

function fromStore(e: unknown): SshKeyError {
  if (e instanceof SshKeyError) return e;
  const msg = (e as { message?: string } | null)?.message ?? String(e);
  if (/cancel|user_cancel|authentication/i.test(msg)) return new SshKeyError('cancelled', msg);
  return new SshKeyError('failed', msg);
}

/** Make a new key (replacing any old one) and lock it. Returns the public record to enrol. */
export async function createKey(hubUrl: string, label: string): Promise<SshKeyRecord> {
  await needBiometric();
  const key = keyFromSeed(Crypto.getRandomBytes(32));
  try {
    await SecureStore.setItemAsync(SECRET, privateKeyText(key, label), LOCKED);
  } catch (e) {
    throw fromStore(e);
  }
  const rec: SshKeyRecord = { hubUrl, line: publicLine(key.publicKey, label), fingerprint: fingerprint(key.publicKey), label };
  await saveRecord(rec);
  return rec;
}

/** The private key text. The system biometric prompt appears here; nothing else may call this. */
export async function unlockKey(): Promise<string> {
  await needBiometric();
  let text: string | null;
  try {
    text = await SecureStore.getItemAsync(SECRET, LOCKED);
  } catch (e) {
    throw fromStore(e);
  }
  if (!text) throw new SshKeyError('missing', 'no key');
  return text;
}

export async function deleteKey(): Promise<void> {
  try {
    await SecureStore.deleteItemAsync(SECRET, LOCKED);
  } catch {
    /* already gone */
  }
  await deleteSecret(PUBLIC);
}

export type { PhoneKey };
