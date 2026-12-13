<!-- SPDX-License-Identifier: Apache-2.0 -->
# Latitude daily hardware checks

These pytest checks cover the machine-readable part of the [lab-ring daily-task suite](../../docs/leap/PIPELINE.md). Run them against the permanent Latitude 5540 lab box. Point the client at the actual lab HTTPS origin, for example using the private settings below. Keep the transcript and XML outside the checkout.

```sh
export LATITUDE_URL=https://<latitude-lan-name>:8443
export LATITUDE_CA=<trusted-local-copy-of-the-box-ca>
export LATITUDE_SETUP_STATE=unclaimed
pytest -q -rs -o junit_family=xunit1 lab-kits/labgrid/test_latitude.py --junitxml="$LAB_REPORT"
```

- Without `LATITUDE_CA`, the health and setup probes can check reachability over self-signed HTTPS. The sign-in check requires a trusted copy of the box CA.
- Set `LATITUDE_INSTALL_CONSOLE` to the serial transcript for the current installer run. A missing marker fails A1. Supply the transcript from the start of the boot.
- Set `LATITUDE_SSH` to an approved SSH alias for the lab box once read-only shell access is available. The suite checks the active RAUC slot, failed services, update state and installed OS version. `LATITUDE_UPDATE_STATE` defaults to `idle`. Pass the build's `LATITUDE_EXPECTED_VERSION` for exact comparison with the OS image version and `LATITUDE_AVAILABLE_VERSION` when a version should be offered.
- For G5, close the lid and start the test with `LATITUDE_LID_CLOSED=1`. Leave it closed for the 30-second probe. The test checks lid state, health and continuity of the same boot.
- For C1, use the Mac once setup is ready and Zeus has created Keychain service `latitude-lab` under account `legacy`. Set `LATITUDE_OWNER` to the OneMind owner username and run the command below. HTTPS goes directly from the Mac to OneMind. The password is read once from stdin. The signed-in result includes the gateway version.

```sh
security find-generic-password -a legacy -s latitude-lab -w |
  LATITUDE_PASSWORD_STDIN=1 pytest -q -rs -s -o junit_family=xunit1 lab-kits/labgrid/test_latitude.py \
  -k sign_in --junitxml="$LAB_SIGNED_IN_REPORT"
```

Screens that require human judgement and update installation or rollback are separate checklist actions.
