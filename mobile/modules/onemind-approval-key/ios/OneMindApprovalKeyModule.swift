// SPDX-License-Identifier: Apache-2.0
// UNVERIFIED: written without Xcode; build and run on a real iPhone before relying on it.
import CryptoKit // SecureEnclave.isAvailable
import ExpoModulesCore
import Foundation
import LocalAuthentication
import Security

/// The phone's approval key (#703) on iPhone: an EC P-256 key in the Secure Enclave that signs one approval.
/// Same JS interface and payload as the Android module (mobile/modules/onemind-approval-key/index.ts).
///
/// - The key is made inside the Secure Enclave and cannot be exported.
/// - Face ID / Touch ID on every use: access control is .biometryCurrentSet, never a passcode fallback.
/// - Adding a finger or face invalidates the key (.biometryCurrentSet); the app must enrol again.
/// JS only ever sees the public key (SubjectPublicKeyInfo DER, base64url) and DER signatures.
public class OneMindApprovalKeyModule: Module {
  private static let tag = Data("onemind.approval.v1".utf8)
  // SubjectPublicKeyInfo header for an uncompressed P-256 point (RFC 5480), 26 bytes.
  private static let spkiHead: [UInt8] = [
    0x30, 0x59, 0x30, 0x13, 0x06, 0x07, 0x2a, 0x86, 0x48, 0xce, 0x3d, 0x02, 0x01, 0x06, 0x08, 0x2a,
    0x86, 0x48, 0xce, 0x3d, 0x03, 0x01, 0x07, 0x03, 0x42, 0x00,
  ]

  private func b64url(_ d: Data) -> String {
    d.base64EncodedString().replacingOccurrences(of: "+", with: "-")
      .replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
  }

  private func biometrics() -> String {
    var err: NSError?
    if LAContext().canEvaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, error: &err) { return "ok" }
    switch LAError.Code(rawValue: err?.code ?? 0) {
    case .biometryNotEnrolled: return "none_enrolled"
    case .biometryNotAvailable: return "no_hardware"
    default: return "unavailable"
    }
  }

  private func query(_ extra: [String: Any] = [:]) -> [String: Any] {
    var q: [String: Any] = [
      kSecClass as String: kSecClassKey,
      kSecAttrApplicationTag as String: Self.tag,
      kSecAttrKeyType as String: kSecAttrKeyTypeECSECPrimeRandom,
    ]
    for (k, v) in extra { q[k] = v }
    return q
  }

  private func privateKey(context: LAContext? = nil) -> (SecKey?, OSStatus) {
    var extra: [String: Any] = [kSecReturnRef as String: true]
    if let context = context { extra[kSecUseAuthenticationContext as String] = context }
    var item: CFTypeRef?
    let status = SecItemCopyMatching(query(extra) as CFDictionary, &item)
    return (status == errSecSuccess ? (item as! SecKey) : nil, status)
  }

  private func spki(of key: SecKey) -> String? {
    guard let pub = SecKeyCopyPublicKey(key),
          let raw = SecKeyCopyExternalRepresentation(pub, nil) as Data?, raw.count == 65 else { return nil }
    return b64url(Data(Self.spkiHead) + raw)
  }

  private func publicKeyOrNull() -> String? {
    // The lookup never prompts: with no context it only returns a reference.
    let ctx = LAContext()
    ctx.interactionNotAllowed = true
    return privateKey(context: ctx).0.flatMap { spki(of: $0) }
  }

  private func remove() { SecItemDelete(query() as CFDictionary) }

  public func definition() -> ModuleDefinition {
    Name("OneMindApprovalKey")

    Function("status") { () -> [String: Any?] in
      return [
        "biometrics": self.biometrics(),
        // "StrongBox" on Android; here: this phone has a Secure Enclave.
        "strongBoxAvailable": SecureEnclave.isAvailable,
        "publicKey": self.publicKeyOrNull(),
      ]
    }

    // The challenge is Android Key Attestation's (#1705); Apple App Attest is its own issue (#1707), so it is
    // ignored here and no chain is returned: the box records the key as hardware-reported (L1).
    AsyncFunction("create") { (challenge: String?, promise: Promise) in
      guard self.biometrics() == "ok" else {
        promise.reject("ERR_NO_BIOMETRIC", "Face ID or Touch ID is not set up on this phone")
        return
      }
      guard SecureEnclave.isAvailable else {
        promise.reject("ERR_FAILED", "this device has no Secure Enclave")
        return
      }
      self.remove()
      var acErr: Unmanaged<CFError>?
      guard let access = SecAccessControlCreateWithFlags(
        nil, kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly, [.privateKeyUsage, .biometryCurrentSet], &acErr)
      else {
        promise.reject("ERR_FAILED", "access control: \(String(describing: acErr?.takeRetainedValue()))")
        return
      }
      let attrs: [String: Any] = [
        kSecAttrKeyType as String: kSecAttrKeyTypeECSECPrimeRandom,
        kSecAttrKeySizeInBits as String: 256,
        kSecAttrTokenID as String: kSecAttrTokenIDSecureEnclave,
        kSecPrivateKeyAttrs as String: [
          kSecAttrIsPermanent as String: true,
          kSecAttrApplicationTag as String: Self.tag,
          kSecAttrAccessControl as String: access,
        ],
      ]
      var err: Unmanaged<CFError>?
      guard let key = SecKeyCreateRandomKey(attrs as CFDictionary, &err), let pub = self.spki(of: key) else {
        promise.reject("ERR_FAILED", "key creation failed: \(String(describing: err?.takeRetainedValue()))")
        return
      }
      promise.resolve(["publicKey": pub, "securityLevel": "secure-enclave"])
    }

    /// Face ID / Touch ID prompt, then ECDSA P-256 SHA-256 over the UTF-8 payload (DER, base64url).
    AsyncFunction("sign") { (payload: String, title: String, subtitle: String, promise: Promise) in
      let ctx = LAContext()
      ctx.localizedFallbackTitle = "" // no passcode button
      ctx.localizedReason = "\(title). \(subtitle)"
      let (found, status) = self.privateKey(context: ctx)
      guard let key = found else {
        // A new finger or face removes the key (.biometryCurrentSet): it is then simply not found. Delete and
        // report "no key" only for that. Any other status (for example errSecInteractionNotAllowed while the
        // phone is locked) is temporary: keep the key and report a failure.
        if status == errSecItemNotFound {
          self.remove()
          promise.reject("ERR_NO_KEY", "no approval key on this phone")
        } else if status == errSecUserCanceled {
          promise.reject("ERR_CANCELLED", "cancelled")
        } else {
          promise.reject("ERR_FAILED", "the approval key could not be read (status \(status))")
        }
        return
      }
      DispatchQueue.global(qos: .userInitiated).async {
        var err: Unmanaged<CFError>?
        // The system biometric prompt appears here, inside the Secure Enclave operation.
        guard let sig = SecKeyCreateSignature(key, .ecdsaSignatureMessageX962SHA256,
                                              Data(payload.utf8) as CFData, &err) as Data?
        else {
          let e = err?.takeRetainedValue() as Error? as NSError?
          switch LAError.Code(rawValue: e?.code ?? 0) {
          case .userCancel, .systemCancel, .appCancel, .userFallback:
            promise.reject("ERR_CANCELLED", "cancelled")
          case .biometryLockout:
            promise.reject("ERR_LOCKOUT", "biometry is locked")
          default:
            promise.reject("ERR_FAILED", e?.localizedDescription ?? "signing failed")
          }
          return
        }
        promise.resolve(self.b64url(sig))
      }
    }

    Function("remove") { self.remove() }
  }
}
