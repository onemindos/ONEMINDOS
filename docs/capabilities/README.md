<!-- SPDX-License-Identifier: Apache-2.0 -->
# Maintaining the capabilities catalogue

The [catalogue](../CAPABILITIES.md) maps capabilities to their code and to the places people can use them. It starts with existing OneMind capabilities. The check applies to additions from the PR's base, so older packages and endpoints can be documented as their areas are updated.

Add one `docs/capabilities/<id>.yaml` file for each new capability. Use a stable, lowercase id with dashes and match the filename. A capability can cover more than one package, endpoint or declaration. When extending a documented capability, update its existing file.

- `summary` explains what the capability does in plain words.
- `lives` points to its implementation in the repository.
- `reach` lists its available `screen`, `cli`, `api` or `mcp` entry points.
- `licence` names its SPDX licence and the applicable licence of any named engine. Include the Debian archive area for new Debian packages.
- `added_by_pr` is the number of the PR that introduces the capability. Add it to the branch once the draft PR has a number.
- `covers` lists the exact keys this capability accounts for. Use the keys printed by `check`.

| Key | Spelling |
| --- | --- |
| `packages` | `"os/rootfs/packages/debian-common.txt: package-name"`. The scope includes shared, firmware, and board package lists. Put each new package token in the entry, even when several share one line in the package list. |
| `kits` | Path of a new file under `kits/`. |
| `openapi` | HTTP method and path template, such as `"GET /v1/files/roots"`. |
| `manifest` | Manifest path followed by the operation id from `spec.operations`, the HTTP call from `spec.routes.calls`, or `tool <name>` for `spec.extensions.tools`. For example, `"apps/my-plugin/onemind.app.yaml: tool status"` covers a Market tool named `status`. |

From the repository root, using the [developer environment](../learning/mac-dev-loop.md#native-tests-no-docker-or-vm-needed), run both commands and commit the regenerated page.

```sh
python3 -I scripts/capabilities.py render
python3 -I scripts/capabilities.py check
```

`check` compares the working tree with the merge base of `origin/main` and `HEAD`. Pass `--base <commit>` to choose the exact base. CI compares the test merge commit with its target branch parent on a PR. When merging `main` into a branch or combining several branches in a train, merge the YAML entries first and rerun `render` on the combined tree. Stage the regenerated page and run `check --base <target-commit>` before testing the train.

This is W0-2 from the [Codex lanes plan](../../research-output/debian-deep/09-CODEX-LANES.md). Package licence and source details are maintained through the [release licence workflow](../learning/licence-compliance-workflow.md).
