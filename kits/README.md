<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian software kits

The [W0-3 kit manifest](../research-output/debian-deep/09-CODEX-LANES.md#42-kit-forge)
describes software that OneMind can package for its read-only OS. The first
manifest proves the format with Debian's `fzf`.
[Debian package metadata](https://packages.debian.org/trixie/fzf) and
[copyright notice](https://metadata.ftp-master.debian.org/changelogs/main/f/fzf/fzf_0.60.3-1_copyright).

On Debian 13, install `ca-certificates`, `python3-apt`, `python3-jsonschema`
and `python3-yaml` for the same checks as the kits workflow.

```sh
PYTHONPATH=scripts/kits python3 -m unittest discover -s scripts/kits/tests -v
python3 scripts/kits/validate.py kits/*.yaml
python3 scripts/kits/resolve.py kits/*.yaml
```

Use the exact Debian binary name and archive component for each package. Copy a
meaningful phrase from its short Debian description into `description_contains`
so a similarly named but unrelated package fails the check. Quote the Debian
minimum version, if specified. Use `suite: trixie-backports` for backports.
The default `trixie` selection includes updates and security from the same
snapshot. A board that explicitly allows a component can pass
`--allow-component`. CI uses the default `main` policy.

The resolver uses APT to verify the Debian index at the timestamp in
`os/versions.lock.yaml` and reports exact versions and direct sizes for each
declared architecture. Licence notices come from Debian copyright evidence.
AGPL and unfamiliar licences are flagged for review. Dependency closure,
copyright verification of built contents, pack installation and health-check
execution belong to later steps.

Apply the [catalogue corrections](../research-output/debian-deep/native/CRITIC.md#b-kitsjson-spot-check-30-packages-deep-all-622-automatically)
when turning research entries into manifests. The three robotics entries
declare `status: parked`. Preserve the `needs_internet` flags and list
base-image dependencies under `already_in_image`.
