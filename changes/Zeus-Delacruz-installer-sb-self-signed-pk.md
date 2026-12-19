---
pr: pending
branch: Zeus-Delacruz/installer-sb-self-signed-pk
---
The USB installer can now enrol Secure Boot keys on firmware that wants a self-signed PK. Debian 13's OVMF (edk2 built with PcdRequireSelfSignedPk=TRUE) refused the installer's unsigned PK write with "Permission denied", so CI step I6 always ended with Secure Boot off. The stick now carries PK.auth, the PK write already signed by the PK key where that key lives (build.sh signs it with the throwaway test key; sb_enrol.make_pk_auth does the same at the key ceremony), and the installer writes it only after checking it holds exactly the stick's PK certificate. Without PK.auth the installer behaves as before.
