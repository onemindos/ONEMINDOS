---
pr: pending
branch: export/bundle-encryption
---
Recovery bundles are encrypted to the owner's kit with a hybrid post-quantum and classical recipient (ML-KEM-768 plus X25519), with a separate passphrase recipient, and signed so an importer proves the bundle came from the owner's box. Only the vetted cryptography library is used, with known-answer tests and a boot-time probe on the installed image.
