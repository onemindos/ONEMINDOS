// SPDX-License-Identifier: Apache-2.0
// JS side of the approval-key module (#703): Android Keystore (StrongBox/TEE) and iPhone Secure Enclave, one
// interface and one signed payload. In tests and in Expo Go the native module is absent and `approvalKeyNative` is undefined; callers treat that as "not on this phone".
import { requireOptionalNativeModule } from 'expo';

export type Biometrics = 'ok' | 'none_enrolled' | 'no_hardware' | 'update_required' | 'unavailable';
export type SecurityLevel = 'strongbox' | 'tee' | 'secure-enclave' | 'software';

export interface CreatedKey {
  publicKey: string;
  securityLevel: SecurityLevel;
  chain?: string[] | null;
}

export interface ApprovalKeyNative {
  status(): { biometrics: Biometrics; strongBoxAvailable: boolean; publicKey: string | null };
  /**
   * New key (any old one is replaced): SubjectPublicKeyInfo DER, base64url. With the box's one-time
   * `challenge` (base64url, #1705) Android makes it with Key Attestation and returns the Keystore's
   * certificate chain (each DER base64url, leaf first); iPhone ignores the challenge and returns no chain.
   * Pass `null` for no challenge (the native side takes a nullable argument).
   */
  create(challenge?: string | null): Promise<CreatedKey>;
  /** System biometric prompt, then ECDSA P-256 SHA-256 over `payload` (UTF-8). DER, base64url. */
  sign(payload: string, title: string, subtitle: string): Promise<string>;
  remove(): void;
}

/** Native rejection codes (ApprovalKeyModule.kt, OneMindApprovalKeyModule.swift). */
export type ApprovalKeyCode = 'ERR_CANCELLED' | 'ERR_NO_KEY' | 'ERR_KEY_INVALIDATED' | 'ERR_NO_BIOMETRIC' | 'ERR_LOCKOUT' | 'ERR_FAILED';

export const approvalKeyNative: ApprovalKeyNative | undefined =
  requireOptionalNativeModule<ApprovalKeyNative>('OneMindApprovalKey') ?? undefined;
