---
pr: pending
branch: alpha/phone-attest
---
The box now verifies Android Key Attestation when the owner's phone enrols its approval key (#1697, founder decision 2026-12-04). The phone asks for a one-time nonce (POST /v1/auth/approver-keys/attestation-challenge), makes its key with that nonce, and sends the certificate chain with key_kind hardware-attested. The gateway checks the chain against Google's public attestation roots and a revocation snapshot shipped in the image (offline), and the statement the secure hardware signed: TEE or StrongBox, generated on the chip, a fingerprint or face on every use, the box's nonce, a verified locked boot, the OneMind app. The key is recorded at L2, or L3 when only a biometric unlocks it; only the chain digest, hardware kind, model and level are kept. Approvals still treat every approver key as L1 until #1706, so D-028 is unchanged. Phone app side is #1705, iPhone is #1707.
