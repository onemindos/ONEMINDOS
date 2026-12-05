---
pr: pending
branch: alpha/phone-attest-app
---
The OneMind phone app now proves where its approval key lives (#1705, phone side of #1697). On Android it asks the box for a one-time nonce, makes the key with Android Key Attestation (StrongBox when the phone has one, else the TEE; a fingerprint or face on every use, never a PIN), and enrols it as hardware-attested with the Keystore certificate chain. The approval-key card shows the level the box recorded: Proven (L3) fingerprint or face only, Proven (L2), or Device check (L1). When the box refuses the proof (an unlocked bootloader, a revoked certificate, an unofficial build and so on) the same key is enrolled once more as hardware-reported (L1) and the card says why in plain words; the nonce is never reused. A box without the nonce route and the iPhone keep the unverified path. No device IDs (serial, IMEI) are ever requested.
