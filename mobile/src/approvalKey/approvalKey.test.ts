// SPDX-License-Identifier: Apache-2.0
// #703: the phone's approval key. A real P-256 key (noble) stands in for the Keystore; the checks are real.
import type { ApprovalKeyNative } from '../../modules/onemind-approval-key';
import { Features, HttpApi, OP } from '../api/client';
import { makeActions } from '../api/fixtures';
import { ApiError, type Action, type ApproverKey, type ApproveOptions } from '../api/types';
import { decide } from '../lib/approvals';
import { toB64url } from '../lib/device';
import type { Passkeys } from '../lib/webauthn';
import { v0Api } from '../test/fakes';
import { fakeKey } from './testKey';
import {
  attestationRefusalText,
  enrol,
  enrolMessage,
  forget,
  levelLabel,
  keyRemembers,
  levelNote,
  loadRecord,
  makeSigner,
  pointFromSpki,
  signingPayload,
  verifyDeviceSignature,
  type ApprovalKeyRecord,
} from '.';

let n = 0;
const challenge = () => `Y2hhbGxlbmdl${++n}`;
const card = (over: Partial<Action> = {}): Action => ({ ...makeActions(Date.now())[0]!, plan_sha256: 'sha256:plan-a', risk: 'write', ...over });
function optsFor(a: Action, over: Partial<ApproveOptions> = {}): ApproveOptions {
  const o = { challenge: challenge(), action_sha256: 'sha256:act', plan_sha256: a.plan_sha256 ?? null, expires_at: '2030-01-01T00:00:00Z', ...over };
  return { ...o, device_payload: signingPayload(o.challenge, a.id, o.action_sha256, o.plan_sha256), ...over };
}
const v1 = new Features([OP.approveOptions, OP.approverKeys], 'openapi');
const rec = (spki: string): ApprovalKeyRecord => ({ hubUrl: 'https://hub.example', keyId: 'ak_1', publicKey: spki, securityLevel: 'strongbox' });

describe('signing payload', () => {
  it('is the gateway payload: tag, action id, action hash, plan hash or "-", challenge (approver_keys.signing_payload)', () => {
    expect(signingPayload('c', 'act-1', 'sha256:a', 'sha256:p')).toBe('onemind-approve-v1\nact-1\nsha256:a\nsha256:p\nc');
    expect(signingPayload('c', 'act-1', 'sha256:a', null)).toBe('onemind-approve-v1\nact-1\nsha256:a\n-\nc');
  });

  it('accepts only a P-256 SubjectPublicKeyInfo and only a signature by that key over that payload', () => {
    const k = fakeKey();
    expect(pointFromSpki(k.spki)).toHaveLength(65);
    expect(() => pointFromSpki(toB64url(new Uint8Array(91)))).toThrow(/P-256/);
    expect(verifyDeviceSignature(k.spki, 'x', k.signDer('x'))).toBe(true);
    expect(verifyDeviceSignature(k.spki, 'y', k.signDer('x'))).toBe(false);
    expect(verifyDeviceSignature(fakeKey().spki, 'x', k.signDer('x'))).toBe(false);
  });
});

describe('approving with the approval key', () => {
  function setup(over: { native?: Partial<ApprovalKeyNative>; options?: (a: Action) => ApproveOptions; approve?: jest.Mock } = {}) {
    const k = fakeKey();
    Object.assign(k.native, over.native ?? {});
    const approve = over.approve ?? jest.fn(async () => ({ ...card(), state: 'accepted' as const }));
    const approveOptions = jest.fn(async () => (over.options ?? optsFor)(card()));
    const api = v0Api({ approveOptions, approve });
    const ctx = { features: v1, ownerHasPasskey: false, hubUrl: 'https://hub.example', approvalKey: makeSigner(rec(k.spki), k.native, new Set()) };
    return { k, api, approve, approveOptions, ctx };
  }

  it('signs the payload inside the biometric prompt, shows the plan, and sends a signature that verifies', async () => {
    const { k, api, approve, ctx } = setup();
    const r = await decide(api, card(), 'approve', ctx);
    expect(r).toMatchObject({ ok: true, message: "Approved with this phone's approval key: Install ollama (accepted)." });
    const [payload, title, subtitle] = k.native.sign.mock.calls[0]!;
    expect(title).toBe('Approve: Install ollama');
    expect(subtitle).toMatch(/^Plan plan-a · Reversible change$/);
    const body = approve.mock.calls[0]![1];
    expect(body).toMatchObject({ plan_sha256: 'sha256:plan-a', device_signature: { key_id: 'ak_1', challenge: expect.any(String) } });
    expect(body.webauthn).toBeUndefined();
    expect(verifyDeviceSignature(k.spki, payload, body.device_signature.signature)).toBe(true);
  });

  it('refuses a changed plan: the hub plan differs from the card, nothing is signed or sent', async () => {
    const { k, api, approve, ctx } = setup({ options: (a) => optsFor(a, { plan_sha256: 'sha256:plan-b' }) });
    const r = await decide(api, card(), 'approve', ctx);
    expect(r).toMatchObject({ ok: false, reason: 'plan_changed' });
    expect(k.native.sign).not.toHaveBeenCalled();
    expect(approve).not.toHaveBeenCalled();
  });

  it('refuses a payload for another plan than the card shows, even when plan_sha256 matches', async () => {
    const a = card();
    const forged = (x: Action) => {
      const o = optsFor(x);
      return { ...o, device_payload: signingPayload(o.challenge, x.id, o.action_sha256, 'sha256:plan-b') };
    };
    const { k, api, approve, ctx } = setup({ options: forged });
    const r = await decide(api, a, 'approve', ctx);
    expect(r).toMatchObject({ ok: false, code: 'approval_key', reason: 'payload_mismatch' });
    expect(k.native.sign).not.toHaveBeenCalled();
    expect(approve).not.toHaveBeenCalled();
  });

  it('refuses a replayed signature: an old signature for a new challenge never reaches the hub', async () => {
    const { k, api, approve, ctx } = setup();
    expect(await decide(api, card(), 'approve', ctx)).toMatchObject({ ok: true });
    const old = approve.mock.calls[0]![1].device_signature.signature as string;
    k.native.sign.mockImplementationOnce(async () => old);
    const r = await decide(api, card(), 'approve', ctx);
    expect(r).toMatchObject({ ok: false, reason: 'bad_signature' });
    expect(approve).toHaveBeenCalledTimes(1);
  });

  it('refuses a replayed challenge: the same challenge is never signed twice', async () => {
    const fixed = optsFor(card());
    const { k, api, approve, ctx } = setup({ options: () => fixed });
    expect(await decide(api, card(), 'approve', ctx)).toMatchObject({ ok: true });
    expect(await decide(api, card(), 'approve', ctx)).toMatchObject({ ok: false, reason: 'replay' });
    expect(k.native.sign).toHaveBeenCalledTimes(1);
    expect(approve).toHaveBeenCalledTimes(1);
  });

  it.each([[true], [''], [{ ok: true }], [undefined]])('refuses a bare success flag (%p) from the native side', async (flag) => {
    const { api, approve, ctx } = setup({ native: { sign: jest.fn(async () => flag as unknown as string) } });
    const r = await decide(api, card(), 'approve', ctx);
    expect(r).toMatchObject({ ok: false, code: 'approval_key', reason: 'bad_signature' });
    expect(approve).not.toHaveBeenCalled();
  });

  it('a new enrolment (key invalidated) is refused and says how to set the key up again', async () => {
    const err = Object.assign(new Error('a new fingerprint or face was added'), { code: 'ERR_KEY_INVALIDATED' });
    const { api, approve, ctx } = setup({ native: { sign: jest.fn(async () => Promise.reject(err)) } });
    const r = await decide(api, card(), 'approve', ctx);
    expect(r).toMatchObject({ ok: false, reason: 'invalidated' });
    expect(r.message).toMatch(/Set up the approval key again/);
    expect(approve).not.toHaveBeenCalled();
  });

  it('when the hub refuses a device key for this risk (F-2), it falls back to the passkey', async () => {
    const assertion = { id: 'c', clientDataJSON: 'd', authenticatorData: 'e', signature: 'f' };
    const passkeys: Passkeys = { supported: () => true, get: jest.fn(async () => assertion), create: jest.fn() };
    const approve = jest
      .fn()
      .mockRejectedValueOnce(new ApiError(401, 'unauthenticated', 'approve this with your passkey', { reason: 'step_up_required' }))
      .mockResolvedValueOnce({ ...card(), state: 'accepted', approval: 'passkey' });
    const { api, ctx } = setup({ approve });
    const r = await decide(api, card({ risk: 'destructive' }), 'approve', { ...ctx, passkeys });
    expect(r).toMatchObject({ ok: true, message: expect.stringMatching(/with your passkey/) });
    expect(approve.mock.calls[0][1].device_signature).toBeDefined();
    expect(approve.mock.calls[1][1]).toMatchObject({ webauthn: assertion });
    expect(approve.mock.calls[1][1].device_signature).toBeUndefined();
  });

  it('a hub without device signing (no device_payload) gets a plain approval, not a surprise passkey prompt', async () => {
    const plain = (a: Action) => {
      const o: Partial<ApproveOptions> = optsFor(a);
      delete o.device_payload;
      return o as ApproveOptions;
    };
    const passkeys: Passkeys = { supported: () => true, get: jest.fn(), create: jest.fn() };
    const { k, api, approve, ctx } = setup({ options: plain });
    const r = await decide(api, card(), 'approve', { ...ctx, passkeys });
    expect(r).toMatchObject({ ok: true });
    expect(k.native.sign).not.toHaveBeenCalled();
    expect(passkeys.get).not.toHaveBeenCalled();
    expect(approve.mock.calls[0]![1]).toEqual({ plan_sha256: 'sha256:plan-a' });
  });

  it('the live client sends device_signature in the approve body', async () => {
    const fetchFn = jest.fn(async () => new Response(JSON.stringify(card()), { status: 200, headers: { 'Content-Type': 'application/json' } }));
    const sig = { key_id: 'ak_1', challenge: 'c', signature: 's' };
    await new HttpApi({ token: 't', baseUrl: 'https://h', fetchFn }).approve('a', { device_signature: sig });
    const init = (fetchFn.mock.calls[0] as unknown as [string, RequestInit])[1];
    expect(JSON.parse(init.body as string)).toEqual({ device_signature: sig });
  });
});

describe('enrolment', () => {
  it('registers the public key as hardware-reported and remembers it for this hub only', async () => {
    const k = fakeKey();
    const approverKeyRegister = jest.fn(async () => ({ key_id: 'ak_9', label: 'Android phone', key_kind: 'hardware-reported', fingerprint: 'sha256:x', created_at: '', last_used_at: null, revoked_at: null }));
    const api = v0Api({ approverKeyRegister });
    const r = await enrol(api, 'https://hub.example', 'Android phone', k.native);
    expect(approverKeyRegister).toHaveBeenCalledWith({ public_key: k.spki, label: 'Android phone', key_kind: 'hardware-reported' });
    expect(r).toMatchObject({ keyId: 'ak_9', securityLevel: 'strongbox' });
    expect(await loadRecord('https://hub.example')).toEqual(r);
    expect(await loadRecord('https://other.example')).toBeNull();

    const approverKeyRevoke = jest.fn(async () => undefined);
    await forget(v0Api({ approverKeyRevoke }), r, k.native);
    expect(approverKeyRevoke).toHaveBeenCalledWith('ak_9');
    expect(k.native.remove).toHaveBeenCalled();
    expect(await loadRecord('https://hub.example')).toBeNull();
  });

  it('a software key is reported as software, and a hub refusal deletes the new key', async () => {
    const k = fakeKey();
    k.native.create.mockResolvedValueOnce({ publicKey: k.spki, securityLevel: 'software' as never });
    const approverKeyRegister = jest.fn(async () => {
      throw new ApiError(401, 'unauthenticated', 'sign in again with your passkey', { reason: 'step_up_required' });
    });
    await expect(enrol(v0Api({ approverKeyRegister }), 'https://hub.example', 'p', k.native)).rejects.toMatchObject({ reason: 'step_up_required' });
    expect((approverKeyRegister.mock.calls[0] as unknown as [{ key_kind: string }])[0].key_kind).toBe('software');
    expect(k.native.remove).toHaveBeenCalled();
  });

  it('an iPhone Secure Enclave key registers as hardware-reported and is named in the UI map', async () => {
    const k = fakeKey();
    k.native.create.mockResolvedValueOnce({ publicKey: k.spki, securityLevel: 'secure-enclave' as never });
    const approverKeyRegister = jest.fn(async () => ({ key_id: 'ak_ios', label: 'iPhone', key_kind: 'hardware-reported', fingerprint: 'f', created_at: '', last_used_at: null, revoked_at: null }));
    const r = await enrol(v0Api({ approverKeyRegister }), 'https://hub.example', 'iPhone', k.native);
    expect(approverKeyRegister).toHaveBeenCalledWith({ public_key: k.spki, label: 'iPhone', key_kind: 'hardware-reported' });
    expect(r.securityLevel).toBe('secure-enclave');
    // The Secure Enclave signs the same payload as the Keystore: a DER signature that verifies against the SPKI.
    const sig = await makeSigner(r, k.native, new Set()).sign(card(), optsFor(card()), { title: 't', subtitle: 's' });
    expect(sig.key_id).toBe('ak_ios');
  });

  it('without the native module (Expo Go, or a build without it) there is no enrolment', async () => {
    await expect(enrol(v0Api({ approverKeyRegister: jest.fn() }), 'https://hub.example', 'p', undefined)).rejects.toMatchObject({ kind: 'not_on_phone' });
  });
});

describe('enrolment with Android Key Attestation (#1705)', () => {
  const NONCE = 'bm9uY2UtZnJvbS10aGUtYm94';
  const CHAIN = ['bGVhZg', 'aW50ZXJtZWRpYXRl', 'cm9vdA'];
  const key = (over: Partial<ApproverKey> = {}): ApproverKey => ({
    key_id: 'ak_att', label: 'Galaxy S24', key_kind: 'hardware-attested', fingerprint: 'sha256:f',
    level: 'L3', level_reason: 'attested_biometric_only', security_level: 'tee', model: null,
    created_at: '', last_used_at: null, revoked_at: null, ...over,
  });
  const refusal = (code: string) =>
    new ApiError(422, 'conflict', "this phone's key attestation was refused", { reason: 'attestation_refused', details: [{ attestation: code }] });

  function setup(over: { register?: jest.Mock; challenge?: jest.Mock; chain?: string[] | null; level?: string } = {}) {
    const k = fakeKey();
    k.native.create.mockImplementation(async (c?: string | null) => ({
      publicKey: k.spki,
      securityLevel: (over.level ?? 'strongbox') as never,
      chain: over.chain === undefined ? (c ? CHAIN : null) : over.chain,
    }));
    const approverKeyAttestationChallenge = over.challenge ?? jest.fn(async () => ({ challenge: NONCE, expires_at: '2030-01-01T00:00:00Z' }));
    const approverKeyRegister = over.register ?? jest.fn(async () => key());
    const api = v0Api({ approverKeyRegister, approverKeyAttestationChallenge });
    return { k, api, approverKeyRegister, approverKeyAttestationChallenge };
  }

  it('asks the box for a nonce, makes the key with it, and registers hardware-attested with the chain', async () => {
    const { k, api, approverKeyRegister, approverKeyAttestationChallenge } = setup();
    const r = await enrol(api, 'https://hub.example', 'Galaxy S24', k.native, 'android');
    expect(approverKeyAttestationChallenge).toHaveBeenCalledTimes(1);
    expect(k.native.create).toHaveBeenCalledWith(NONCE);
    expect(approverKeyRegister).toHaveBeenCalledTimes(1);
    expect(approverKeyRegister).toHaveBeenCalledWith({
      public_key: k.spki,
      label: 'Galaxy S24',
      key_kind: 'hardware-attested',
      attestation: { format: 'android-key', challenge: NONCE, chain: CHAIN },
    });
    expect(r).toMatchObject({ keyId: 'ak_att', level: 'L3', levelReason: 'attested_biometric_only' });
    expect(r.attestationRefused).toBeUndefined();
    expect(await loadRecord('https://hub.example')).toEqual(r);
    expect(enrolMessage(r)).toMatch(/recorded it as Proven \(L3\): fingerprint or face only\.$/);
    expect(k.native.remove).not.toHaveBeenCalled();
  });

  it.each(['boot_unverified', 'no_biometric', 'no_user_auth', 'revoked', 'unknown_root', 'chain_untrusted', 'software_key', 'exportable',
    'too_old', 'wrong_app', 'wrong_challenge', 'wrong_key', 'malformed', 'challenge_invalid'])(
    'when the box refuses the attestation (%s) it keeps the key, registers it once as hardware-reported and says why',
    async (code) => {
      const register = jest
        .fn()
        .mockRejectedValueOnce(refusal(code))
        .mockResolvedValueOnce(key({ key_kind: 'hardware-reported', level: 'L1', level_reason: 'not_attested', security_level: null }));
      const { k, api, approverKeyAttestationChallenge } = setup({ register });
      const r = await enrol(api, 'https://hub.example', 'Galaxy S24', k.native, 'android');
      expect(register).toHaveBeenCalledTimes(2);
      expect(register.mock.calls[0][0]).toMatchObject({ key_kind: 'hardware-attested' });
      // The nonce is single use: the second call never claims hardware-attested and carries no attestation.
      expect(register.mock.calls[1][0]).toEqual({ public_key: k.spki, label: 'Galaxy S24', key_kind: 'hardware-reported' });
      expect(approverKeyAttestationChallenge).toHaveBeenCalledTimes(1);
      expect(k.native.create).toHaveBeenCalledTimes(1);
      expect(k.native.remove).not.toHaveBeenCalled();
      expect(r).toMatchObject({ level: 'L1', attestationRefused: code });
      expect(await loadRecord('https://hub.example')).toEqual(r);
      const msg = enrolMessage(r);
      expect(msg).toMatch(/Device check \(L1\), not proven, because /);
      expect(msg).toContain(attestationRefusalText(code));
      expect(attestationRefusalText(code)).not.toMatch(/could not verify/); // every known code has its own words
    },
  );

  it('an unlocked bootloader is named in plain words', () => {
    expect(attestationRefusalText('boot_unverified')).toMatch(/bootloader is unlocked/);
    expect(attestationRefusalText('something_new')).toMatch(/could not verify .*\(something_new\)/);
  });

  it('a refusal without a reason code still falls back, and the message stays honest', async () => {
    const register = jest
      .fn()
      .mockRejectedValueOnce(new ApiError(422, 'conflict', 'refused', { reason: 'attestation_refused' }))
      .mockResolvedValueOnce(key({ key_kind: 'hardware-reported', level: 'L1' }));
    const { k, api } = setup({ register });
    const r = await enrol(api, 'https://hub.example', 'p', k.native, 'android');
    expect(r.attestationRefused).toBe('unknown');
    expect(register).toHaveBeenCalledTimes(2);
  });

  it('a hub without the nonce route (404) gets the hardware-reported path', async () => {
    const challenge = jest.fn(async () => {
      throw new ApiError(404, 'not_found', 'Not Found');
    });
    const register = jest.fn(async () => key({ key_kind: 'hardware-reported', level: undefined, level_reason: undefined }));
    const { k, api } = setup({ challenge, register });
    const r = await enrol(api, 'https://hub.example', 'p', k.native, 'android');
    expect(k.native.create).toHaveBeenCalledWith(null);
    expect(register).toHaveBeenCalledTimes(1);
    expect(register).toHaveBeenCalledWith({ public_key: k.spki, label: 'p', key_kind: 'hardware-reported' });
    expect(r).toMatchObject({ level: 'L1' });
    expect(r.attestationRefused).toBeUndefined();
  });

  it('any other refusal of the nonce (owner only, too many set-ups) is passed through and makes no key', async () => {
    const challenge = jest.fn(async () => {
      throw new ApiError(429, 'rate_limited', 'too many key set-ups in progress', { reason: 'too_many_pending' });
    });
    const { k, api, approverKeyRegister } = setup({ challenge });
    await expect(enrol(api, 'https://hub.example', 'p', k.native, 'android')).rejects.toMatchObject({ reason: 'too_many_pending' });
    expect(k.native.create).not.toHaveBeenCalled();
    expect(approverKeyRegister).not.toHaveBeenCalled();
  });

  it('any other register refusal (step-up, conflict) deletes the new key and is not retried', async () => {
    const register = jest.fn(async () => {
      throw new ApiError(409, 'conflict', 'too many approver keys; revoke one first');
    });
    const { k, api } = setup({ register });
    await expect(enrol(api, 'https://hub.example', 'p', k.native, 'android')).rejects.toMatchObject({ status: 409 });
    expect(register).toHaveBeenCalledTimes(1);
    expect(k.native.remove).toHaveBeenCalled();
  });

  it('an iPhone never asks for the nonce and registers hardware-reported', async () => {
    const { k, api, approverKeyRegister, approverKeyAttestationChallenge } = setup({ level: 'secure-enclave' });
    await enrol(api, 'https://hub.example', 'iPhone', k.native, 'ios');
    expect(approverKeyAttestationChallenge).not.toHaveBeenCalled();
    expect(k.native.create).toHaveBeenCalledWith(null);
    expect((approverKeyRegister.mock.calls[0] as unknown as [{ key_kind: string }])[0].key_kind).toBe('hardware-reported');
  });

  it('a software key or a phone that returns no chain is registered unverified, not as hardware-attested', async () => {
    const soft = setup({ level: 'software' });
    await enrol(soft.api, 'https://hub.example', 'p', soft.k.native, 'android');
    expect(soft.approverKeyRegister.mock.calls[0]).toEqual([{ public_key: soft.k.spki, label: 'p', key_kind: 'software' }]);
    const bare = setup({ chain: null });
    await enrol(bare.api, 'https://hub.example', 'p', bare.k.native, 'android');
    expect(bare.approverKeyRegister.mock.calls[0]).toEqual([{ public_key: bare.k.spki, label: 'p', key_kind: 'hardware-reported' }]);
  });

  it('labels the levels as the card shows them', () => {
    expect(levelLabel('L3')).toBe('Proven (L3): fingerprint or face only');
    expect(levelLabel('L2')).toBe('Proven (L2)');
    expect(levelLabel('L1')).toBe('Device check (L1)');
    expect(levelLabel(undefined)).toBe('Device check (L1)');
    // #1706: the box now honours the recorded level; an unproven key approves once, an iPhone's says why.
    expect(levelNote('L2', 'android')).toBe('Approvals treat this key as proven (L2), so it can also approve and remember dated rules.');
    expect(levelNote('L3', 'android')).toBe('Approvals treat this key as proven (L3), so it can also approve and remember dated rules.');
    expect(levelNote('L1', 'android')).toMatch(/approves one request at a time\. Approve and remember needs a key the box proved/);
    expect(levelNote(undefined, 'android')).toMatch(/approves one request at a time/);
    expect(levelNote('L1', 'ios')).toMatch(/iPhones cannot prove their key to the box yet/);
  });

  it('only a hardware key the box proved may approve and remember (#1706)', () => {
    expect(keyRemembers({ securityLevel: 'tee', level: 'L2' })).toBe(true);
    expect(keyRemembers({ securityLevel: 'strongbox', level: 'L3' })).toBe(true);
    expect(keyRemembers({ securityLevel: 'tee', level: 'L1' })).toBe(false);
    expect(keyRemembers({ securityLevel: 'tee' })).toBe(false);
    expect(keyRemembers({ securityLevel: 'software', level: 'L2' })).toBe(false);
    expect(keyRemembers(null)).toBe(false);
  });

  it('the live client asks for the nonce and sends the chain in the register body; a refusal carries its reason code', async () => {
    const answers = [
      new Response(JSON.stringify({ challenge: NONCE, expires_at: '2030-01-01T00:00:00Z' }), { status: 200, headers: { 'Content-Type': 'application/json' } }),
      new Response(JSON.stringify({ error: 'conflict', message: 'refused', reason: 'attestation_refused', details: [{ attestation: 'boot_unverified' }] }), {
        status: 422,
        headers: { 'Content-Type': 'application/json' },
      }),
    ];
    const fetchFn = jest.fn(async () => answers.shift()!);
    const api = new HttpApi({ token: 't', baseUrl: 'https://h', fetchFn });
    expect(await api.approverKeyAttestationChallenge()).toEqual({ challenge: NONCE, expires_at: '2030-01-01T00:00:00Z' });
    const body = { public_key: 'pk', label: 'p', key_kind: 'hardware-attested' as const, attestation: { format: 'android-key' as const, challenge: NONCE, chain: CHAIN } };
    const err = await api.approverKeyRegister(body).catch((e: unknown) => e);
    const calls = fetchFn.mock.calls as unknown as Array<[string, RequestInit]>;
    expect(calls[0]![0]).toBe('https://h/v1/auth/approver-keys/attestation-challenge');
    expect(calls[0]![1].method).toBe('POST');
    expect(calls[1]![0]).toBe('https://h/v1/auth/approver-keys');
    expect(JSON.parse(calls[1]![1].body as string)).toEqual(body);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 422, reason: 'attestation_refused', details: [{ attestation: 'boot_unverified' }] });
  });
});
