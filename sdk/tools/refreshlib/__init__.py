# SPDX-License-Identifier: Apache-2.0
"""The daily app refresh (sdk/tools/app-refresh, .github/workflows/app-refresh.yml; docs/learning/app-pipeline.md).

versions: which upstream tags an app's version policy allows (spec.updates.track), newest first.
pins:     the newest allowed tag that has every declared arch, pinned by digest, and the rewrite of the app's files.
status:   the refresh status file (apps/_status/refresh.json) and the one `app-broken` issue per app.

Kept out of sdk/tools/applib on purpose: applib is a shared input of the app gate (applib/selection.py), and a change
here must not re-gate every app. The gate itself is unchanged; the refresh only runs it.
"""
