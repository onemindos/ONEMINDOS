---
pr: pending
branch: ma/fx-iphone
status_rows:
  - CORE-MOBILE-IOS | in-review | iPhone approval key and box-trust modules written, UNVERIFIED until built in Xcode
---
iPhone: adds a Secure Enclave approval-key native module (same interface and signed payload as the Android one, Face ID or Touch ID on every use, invalidated by a new face or finger) and a box-trust module that checks the box CA from the pairing QR for the probe and the pairing claim. The app no longer offers Approve with passkey on an iPhone build that has no associated domain; it says the phone cannot approve yet and uses the approval key. The Swift code has not been built in Xcode. The iPhone box-trust module does not yet pin the app's other HTTPS, so a private-CA box is reachable for pairing only.
