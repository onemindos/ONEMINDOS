---
pr: pending
branch: codex/s-cd-release-signing
---
Lane S, part S-CD (D-019): the security nightly now signs real UKIs. The channel bundle for x86_64-efi is built on the signed-UKI route with the Secure Boot db key, and the installer stick's image is signed the same way. Both read the signatures back with sbverify and refuse to ship if they fail. The db key comes from a new GitHub environment, secureboot-signing, and each job first checks that this environment deploys from main only. The scripts refuse a throwaway key in a release, any key whose certificate is not the committed os/secureboot/trust/db.crt, and a real key in a dry run. A YubiKey or other token can sign through a PKCS#11 URI instead of a key file (not yet tried). The stick now carries db.crt and the ceremony's enrolment files for owners who turn Secure Boot on. Until the key ceremony, dry runs sign with a throwaway key and publishing runs on x86 stop at the missing db.crt.
