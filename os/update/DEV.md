<!-- SPDX-License-Identifier: Apache-2.0 -->
# Dev OS updates for the x86 lab hub

The dev channel publishes bundles from trusted `main` builds. Lab images carry
an independent TUF root, a dedicated RAUC CA and the RAUC compatibility name
`onemind-x86_64-efi-dev`. The production-compatible images use their release
trust and cannot consume lab bundles. Reinstall a release image to leave the
lab channel.

## One-time steps for Zeus and Claude

1. Create a disposable, lab-only RAUC CA with subject `CN=OneMind DEV Lab RAUC CA`
   and issue a signer using `os/assemble/signer.ext`. Keep the CA key offline.
   Create a separate lab TUF root and the targets, snapshot and timestamp
   keys with `os/update/tuf-repo.py keygen` and `init-root`. Keep TUF root keys
   offline and compare the public root and CA fingerprints before use.
2. Restrict GitHub environment `os-dev-signing` to trusted `main`. Provide the
   public PEM and JSON as `ONEMIND_DEV_RAUC_CA_PEM` and `ONEMIND_DEV_TUF_ROOT`.
   Set only the lab secrets `ONEMIND_DEV_RAUC_SIGNER_PEM`,
   `ONEMIND_DEV_RAUC_SIGNER_KEY`, `ONEMIND_DEV_TUF_TARGETS_KEY`,
   `ONEMIND_DEV_TUF_SNAPSHOT_KEY` and `ONEMIND_DEV_TUF_TIMESTAMP_KEY`. Set
   repository variable `ONEMIND_DEV_PUBLISH` to `true` after reviewing the inputs.
3. Make the initial image with `make dev-channel-image VERSION=0.1.0-dev DEV_TRUST=<public-dir>`.
   The directory contains only the lab public files `keyring.pem` and `root.json`.
   Install it on the disposable x86 lab hub and complete hub setup.
4. On the lab console as root, create `/data/onemind/dev-update` with mode 0700.
   Write this root-owned `update.conf` there. Adjust the maintenance window to
   when the lab VM may reboot.

   ```text
   channel = dev
   url = https://github.com/onemindos/ONEMINDOS/releases/download/os-channel-dev
   policy = auto
   window = 02:00-05:00
   require_snapshot = false
   ```

   Write exactly `enabled` followed by a newline to the root-owned
   `/data/onemind/dev-update/enabled` file. Start `onemind-update-dev.service` with
   systemctl. Inspect through `onemind update status --config /data/onemind/dev-update/update.conf`.
   To disable, remove the marker and stop the service.

Run `make update-dev-signed BOARD=x86_64-efi` on the R530 through `om-remote`
for the disposable commit and health rollback proof. Metadata and bundles are
verified locally. If the dev channel timestamp expires between main builds,
the engine waits for fresh signed metadata.
