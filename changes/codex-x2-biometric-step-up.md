---
pr: pending
branch: codex/x2-biometric-step-up
---
Biometrics for deeper actions. On the phone, approving through a passkey, letting agents work again after a Stop, and every physical approval now need a fresh fingerprint or face check at that moment (expo-local-authentication, biometrics only, nothing remembered), on top of the passkey step-up the hub already asks for; the gate also exists for Omni, Vault reveal and rotate and adding a mesh device, which wire it in when those screens land. The phone PIN stands in only if the owner turns that on. Stopping never asks. In the Mac app, approving in the tray asks Touch ID in Rust before anything is sent to the box, with the Mac password as an owner choice that is off by default.
