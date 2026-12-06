// SPDX-License-Identifier: Apache-2.0
// The phone's hardware approval key (#703, gateway side #702). An EC P-256 key in the Android Keystore
// (StrongBox when the phone has one) signs one approval inside the system biometric prompt. The hub keeps
// only the public key, and checks the signature, the plan hash, expiry and single use; the phone checks
// first so it never signs something the card does not show, and never sends a "success" without a
// signature that verifies against the key it enrolled.
import { p256 } from '@noble/curves/nist.js';
import { sha256 } from '@noble/hashes/sha2.js';
import { bytesToHex, utf8ToBytes } from '@noble/hashes/utils.js';
import { Platform } from 'react-native';
import { approvalKeyNative, type ApprovalKeyNative, type CreatedKey, type SecurityLevel } from '../../modules/onemind-approval-key';
import type { OneMindApi } from '../api/client';
import { ApiError, type Action, type ApproverKey, type ApproverKeyLevel, type ApproveOptions, type DeviceSignature } from '../api/types';
import { fromB64url } from '../lib/device';
import { deleteSecret, loadSecret, saveSecret } from '../storage';

/** Must match core/onemind_core/identity/approver_keys.py `PAYLOAD_TAG` and `signing_payload`. */
export const PAYLOAD_TAG = 'onemind-approve-v1';

export function signingPayload(challenge: string, actionId: string, actionSha256: string, planSha256: string | null | undefined): string {
  return [PAYLOAD_TAG, actionId, actionSha256, planSha256 || '-', challenge].join('\n');
}

/** Must match approver_keys.py `REMEMBER_TAG` and `remember_payload`: approve AND make the rule the hub showed. */
export const REMEMBER_TAG = 'onemind-approve-remember-v1';

export function rememberPayload(
  challenge: string, actionId: string, actionSha256: string, planSha256: string | null | undefined, ruleSha256: string, summarySha256: string,
): string {
  return [REMEMBER_TAG, actionId, actionSha256, planSha256 || '-', ruleSha256, summarySha256, challenge].join('\n');
}

/** `sha256:<hex>` of the summary text, as the hub computes it (remember.summary_sha256). */
export function summaryHash(text: string): string {
  return `sha256:${bytesToHex(sha256(utf8ToBytes(text)))}`;
}

export type ApprovalKeyFailure =
  | 'not_on_phone'
  | 'no_biometric'
  | 'cancelled'
  | 'lockout'
  | 'invalidated'
  | 'plan_changed'
  | 'payload_mismatch'
  | 'replay'
  | 'bad_signature'
  | 'failed';

export class ApprovalKeyError extends Error {
  constructor(
    readonly kind: ApprovalKeyFailure,
    message: string,
  ) {
    super(message);
    this.name = 'ApprovalKeyError';
  }
}

/** What the person reads when the key could not sign. */
export function approvalKeyMessage(e: ApprovalKeyError): string {
  switch (e.kind) {
    case 'invalidated':
      return 'A new fingerprint or face was added to this phone, so its approval key no longer works. Nothing was approved. Set up the approval key again under Approvals.';
    case 'cancelled':
      return 'Cancelled. Nothing was approved.';
    case 'lockout':
      return 'Too many tries. Unlock the phone with your fingerprint or face first, then approve again.';
    case 'no_biometric':
      return 'This phone has no strong fingerprint or face unlock set up. Add one in the phone settings first.';
    case 'plan_changed':
      return 'The plan changed since this card was loaded. Nothing was approved; check the new version.';
    case 'payload_mismatch':
      return 'The hub asked this phone to sign something other than the card shows. Nothing was signed or approved.';
    case 'replay':
      return 'The hub sent a challenge this phone already signed. Nothing was approved; try again.';
    case 'bad_signature':
      return 'The approval key gave no valid signature. Nothing was approved.';
    default:
      return `The approval key could not sign: ${e.message}. Nothing was approved.`;
  }
}

const NATIVE_KIND: Record<string, ApprovalKeyFailure> = {
  ERR_CANCELLED: 'cancelled',
  ERR_NO_KEY: 'invalidated',
  ERR_KEY_INVALIDATED: 'invalidated',
  ERR_NO_BIOMETRIC: 'no_biometric',
  ERR_LOCKOUT: 'lockout',
};

function fromNative(e: unknown): ApprovalKeyError {
  const code = (e as { code?: string } | null)?.code;
  const message = (e as { message?: string } | null)?.message ?? String(e);
  return new ApprovalKeyError((code && NATIVE_KIND[code]) || 'failed', message);
}

// SubjectPublicKeyInfo header for an id-ecPublicKey / prime256v1 uncompressed point (RFC 5480).
const SPKI_P256 = '3059301306072a8648ce3d020106082a8648ce3d030107034200';

/** The 65-byte uncompressed point inside a base64url P-256 SubjectPublicKeyInfo; throws on anything else. */
export function pointFromSpki(spki: string): Uint8Array {
  const der = fromB64url(spki);
  const head = Array.from(der.slice(0, 26), (b) => b.toString(16).padStart(2, '0')).join('');
  if (der.length !== 91 || head !== SPKI_P256 || der[26] !== 4) throw new ApprovalKeyError('failed', 'not a P-256 public key');
  return der.slice(26);
}

/** True only for a DER ECDSA SHA-256 signature of `payload` by the key in `spki`. */
export function verifyDeviceSignature(spki: string, payload: string, signature: unknown): boolean {
  if (typeof signature !== 'string' || signature.length === 0) return false;
  try {
    return p256.verify(fromB64url(signature), utf8ToBytes(payload), pointFromSpki(spki), { format: 'der', lowS: false });
  } catch {
    return false;
  }
}

/** What this phone remembers about its key on one hub (public data only; the private key stays in the Keystore). */
export interface ApprovalKeyRecord {
  hubUrl: string;
  keyId: string;
  publicKey: string;
  securityLevel: SecurityLevel;
  /** #1705: the level the box recorded at enrolment (absent for keys enrolled before it: L1). */
  level?: ApproverKeyLevel;
  /** The box's level_reason: attested, attested_biometric_only, not_attested or software. */
  levelReason?: string;
  /** Set when the box refused this phone's attestation and the key was enrolled unverified: the box's reason code. */
  attestationRefused?: string;
}

const STORE = 'onemind.approvalkey.v1';

export async function loadRecord(hubUrl: string): Promise<ApprovalKeyRecord | null> {
  const raw = await loadSecret(STORE);
  if (!raw) return null;
  try {
    const r = JSON.parse(raw) as Partial<ApprovalKeyRecord>;
    if (r.hubUrl === hubUrl && typeof r.keyId === 'string' && typeof r.publicKey === 'string' && typeof r.securityLevel === 'string')
      return r as ApprovalKeyRecord;
  } catch {
    /* corrupt: treat as not enrolled */
  }
  return null;
}

/** What the approval-key card says about the level the box recorded (D-028 names). */
export function levelLabel(level: ApproverKeyLevel | undefined): string {
  switch (level) {
    case 'L3':
      return 'Proven (L3): fingerprint or face only';
    case 'L2':
      return 'Proven (L2)';
    default:
      return 'Device check (L1)';
  }
}

/**
 * A plain line under the level (#1706): a key the box proved (L2/L3) approves at that level and may approve and
 * remember (dated rules); any other key approves once. An iPhone's key cannot be proven yet: Apple's App Attest
 * proves the app, not that the key needs Face ID on every use, so the box records it as L1 (honest stub).
 */
export function levelNote(level: ApproverKeyLevel | undefined, platform: string = Platform.OS): string {
  if (level === 'L3') return 'Approvals treat this key as proven (L3), so it can also approve and remember dated rules.';
  if (level === 'L2') return 'Approvals treat this key as proven (L2), so it can also approve and remember dated rules.';
  if (platform === 'ios')
    return 'This iPhone key approves one request at a time. iPhones cannot prove their key to the box yet, so approve and remember needs your passkey.';
  return 'This key approves one request at a time. Approve and remember needs a key the box proved (L2), or your passkey.';
}

/** #1706: this phone's key may approve and remember: kept in secure hardware and proven by the box (L2/L3). */
export function keyRemembers(rec: Pick<ApprovalKeyRecord, 'securityLevel' | 'level'> | null | undefined): boolean {
  return !!rec && rec.securityLevel !== 'software' && (rec.level === 'L2' || rec.level === 'L3');
}

/**
 * Why the box refused this phone's Key Attestation, in plain words. The codes are the gateway's
 * (core/onemind_core/identity/android_attestation.py `AttestationError.reason`, and `challenge_invalid`
 * from identity/service.py).
 */
export function attestationRefusalText(code: string | undefined): string {
  switch (code) {
    case 'boot_unverified':
      return "this phone's bootloader is unlocked, or it runs a system its maker did not sign";
    case 'no_biometric':
      return 'the key also opened with a PIN, pattern or password, not only a fingerprint or face';
    case 'no_user_auth':
      return 'the key did not ask for a fingerprint or face on every use';
    case 'revoked':
      return "Google has revoked this phone's attestation certificate, so its secure hardware can no longer be trusted";
    case 'unknown_root':
    case 'chain_untrusted':
      return "the phone's proof does not lead back to Google's attestation roots that the box knows";
    case 'software_key':
      return 'the key was made in software, not inside secure hardware';
    case 'exportable':
      return 'the key could be taken out of secure hardware';
    case 'too_old':
      return "this phone's secure hardware is too old to prove where the key lives";
    case 'wrong_app':
      return 'the key belongs to a build of the app the box does not know (a test or unofficial build)';
    case 'wrong_challenge':
    case 'challenge_invalid':
      return "the box's one-time check expired or was already used; remove the key and set it up again to retry";
    case 'wrong_key':
      return 'the proof was made for a different key';
    case 'malformed':
      return "the phone's proof could not be read";
    default:
      return `the box could not verify this phone's proof${code ? ` (${code})` : ''}`;
  }
}

/** The message after setting up the key: the level the box recorded, and why it stayed at L1 when it did. */
export function enrolMessage(rec: ApprovalKeyRecord): string {
  const base = 'Approval key set up. Read, write and sensitive approvals now ask for your fingerprint or face.';
  if (rec.attestationRefused)
    return `${base} The box recorded it as ${levelLabel('L1')}, not proven, because ${attestationRefusalText(rec.attestationRefused)}.`;
  return `${base} The box recorded it as ${levelLabel(rec.level)}.`;
}

/** The box's `details[0].attestation` when it refused a key attestation (422 attestation_refused), else undefined. */
function refusedAttestation(e: unknown): string | undefined {
  if (!(e instanceof ApiError) || e.reason !== 'attestation_refused') return undefined;
  return e.details?.find((d) => typeof d.attestation === 'string')?.attestation ?? 'unknown';
}

/**
 * Register a new key with the hub (#702, #1705). The hub asks for a passkey sign-in on this session in the
 * last minutes; its refusal is passed through.
 *
 * On Android the phone first asks the box for a one-time nonce and makes the key with Key Attestation, then
 * registers it as `hardware-attested` with the certificate chain; the box verifies it and records L2 or L3.
 * When the box refuses the attestation (422 attestation_refused) the same key is registered once more as
 * `hardware-reported` (L1) and the record says why; the nonce is single use, so `hardware-attested` is never
 * retried with it. A hub without the nonce route (404), an iPhone, or a key outside secure hardware takes the
 * unverified path: `hardware-reported` (or `software`).
 */
export async function enrol(
  api: OneMindApi,
  hubUrl: string,
  label: string,
  native: ApprovalKeyNative | undefined = approvalKeyNative,
  platform: string = Platform.OS,
): Promise<ApprovalKeyRecord> {
  if (!native || !api.approverKeyRegister) throw new ApprovalKeyError('not_on_phone', 'this phone or hub has no approval keys');
  const register = api.approverKeyRegister.bind(api);
  let nonce: string | undefined;
  if (platform === 'android' && api.approverKeyAttestationChallenge) {
    try {
      nonce = (await api.approverKeyAttestationChallenge()).challenge;
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 404)) throw e; // a hub from before #1697: enrol unverified
    }
  }
  let made: CreatedKey;
  try {
    made = await native.create(nonce ?? null);
  } catch (e) {
    throw fromNative(e);
  }
  pointFromSpki(made.publicKey);
  const unverified = made.securityLevel === 'software' ? 'software' : 'hardware-reported';
  const chain = made.chain ?? [];
  const attest = nonce !== undefined && made.securityLevel !== 'software' && chain.length >= 2;
  try {
    let k: ApproverKey;
    let refused: string | undefined;
    if (attest) {
      try {
        k = await register({
          public_key: made.publicKey,
          label,
          key_kind: 'hardware-attested',
          attestation: { format: 'android-key', challenge: nonce as string, chain },
        });
      } catch (e) {
        refused = refusedAttestation(e);
        if (refused === undefined) throw e;
        k = await register({ public_key: made.publicKey, label, key_kind: unverified });
      }
    } else {
      k = await register({ public_key: made.publicKey, label, key_kind: unverified });
    }
    const rec: ApprovalKeyRecord = {
      hubUrl,
      keyId: k.key_id,
      publicKey: made.publicKey,
      securityLevel: made.securityLevel,
      level: k.level ?? 'L1',
      ...(k.level_reason ? { levelReason: k.level_reason } : {}),
      ...(refused ? { attestationRefused: refused } : {}),
    };
    await saveSecret(STORE, JSON.stringify(rec));
    return rec;
  } catch (e) {
    native.remove();
    throw e;
  }
}

/** Revoke on the hub (best effort: an already-revoked key is fine), delete the key and forget it. */
export async function forget(api: OneMindApi, rec: ApprovalKeyRecord, native: ApprovalKeyNative | undefined = approvalKeyNative): Promise<void> {
  try {
    await api.approverKeyRevoke?.(rec.keyId);
  } catch (e) {
    if (!(e instanceof ApiError && e.code === 'not_found')) throw e;
  }
  native?.remove();
  await deleteSecret(STORE);
}

/** The approval-key half of approvals.ts' StepUp. */
export interface ApprovalSigner {
  sign(action: Action, opts: ApproveOptions, prompt: { title: string; subtitle: string }): Promise<DeviceSignature>;
}

// Challenges this app has signed since it started: a challenge is never signed twice.
const signedChallenges = new Set<string>();

export function makeSigner(rec: ApprovalKeyRecord, native: ApprovalKeyNative, signed: Set<string> = signedChallenges): ApprovalSigner {
  return {
    async sign(action, opts, prompt) {
      if (action.plan_sha256 && opts.plan_sha256 !== action.plan_sha256)
        throw new ApprovalKeyError('plan_changed', 'the plan changed since this card was loaded');
      // Approve and remember: the payload names the rule's hash and the hash of the exact words this phone shows,
      // so the key never signs a rule the person did not read (a changed summary fails here, before the prompt).
      const mem = opts.remember;
      if (mem && summaryHash(mem.summary) !== mem.summary_sha256)
        throw new ApprovalKeyError('payload_mismatch', 'the rule summary does not match its hash');
      const payload = mem
        ? rememberPayload(opts.challenge, action.id, opts.action_sha256, opts.plan_sha256, mem.rule_sha256, mem.summary_sha256)
        : signingPayload(opts.challenge, action.id, opts.action_sha256, opts.plan_sha256);
      if (opts.device_payload !== payload) throw new ApprovalKeyError('payload_mismatch', 'device_payload does not match this card');
      if (signed.has(opts.challenge)) throw new ApprovalKeyError('replay', 'challenge already signed');
      signed.add(opts.challenge);
      let signature: unknown;
      try {
        signature = await native.sign(payload, prompt.title, prompt.subtitle);
      } catch (e) {
        throw fromNative(e);
      }
      if (!verifyDeviceSignature(rec.publicKey, payload, signature)) throw new ApprovalKeyError('bad_signature', 'no valid signature');
      return { key_id: rec.keyId, challenge: opts.challenge, signature: signature as string };
    },
  };
}
