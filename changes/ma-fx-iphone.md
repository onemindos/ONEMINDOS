---
pr: pending
branch: ma/fx-iphone
status_rows: []
---
iPhone: adds a Secure Enclave approval-key native module (same interface and signed payload as the Android one, Face ID or Touch ID on every use, invalidated by a new face or finger) and a box-trust module that checks the box CA from the pairing QR for the probe and the pairing claim. The app no longer offers Approve with passkey on an iPhone build that has no associated domain; it says the phone cannot approve yet and uses the approval key. The Swift code has not been built in Xcode. The iPhone box-trust module pins the box CA for the probe and the pairing claim only: React Native's fetch on iPhone still does not trust that CA, so a box with a private CA pairs but every later API call fails TLS until the phone trusts the CA or the box has a public certificate. Final-review item A3 (iPhone use of a private-CA box) is therefore still open; the follow-up is a native URLSession request path (a delegate that pins the box CA, and a JS fetch replacement that routes through it) or a configuration-profile route.
