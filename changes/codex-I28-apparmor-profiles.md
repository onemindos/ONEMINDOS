---
pr: pending
branch: codex/I28-apparmor-profiles
---
Confine the OneMind services with AppArmor in enforce mode (Lane I I28). Five profiles in the image (/etc/apparmor.d) for the gateway, the node agent onemindd, the host action helper behind host.sock, the firewall read helper and the setup wizard's root helper, each attached to its unit by name (AppArmorProfile=, no "-": the unit fails rather than run unconfined). Each profile has exactly its unit's capabilities, write access only to its unit's writable paths plus the sockets it connects to, and runs programs only under itself and only from the read-only slot (one documented exception: the gateway's kubectl, which k3s extracts under the gateway's home). The image build compiles every profile and enables apparmor.service; a unit test checks the profiles against their units, and first-boot check F37 (pre-registered) proves they load in enforce mode and confine the running services in CI's image battery.
