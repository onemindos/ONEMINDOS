# SPDX-License-Identifier: Apache-2.0
"""Refuse unprepared translation models before LibreTranslate can download anything (#129)."""
import os
import sys


def main():
    if os.environ.get("ONEMIND_MODEL_LICENCES_REVIEWED", "false").lower() != "true":
        print("Blocked: the owner must review licences for the installed translation and sentence-splitting models.",
              file=sys.stderr)
        return 2
    from argostranslate import package

    directions = {(p.from_code, p.to_code) for p in package.get_installed_packages()}
    if not {("en", "es"), ("es", "en")} <= directions:
        print("Blocked: prepare reviewed English-to-Spanish and Spanish-to-English models first; no models downloaded.",
              file=sys.stderr)
        return 2
    # The upstream boot installs packages automatically when fewer than two are present.
    # Only enter it with both required directions installed and updates explicitly disabled.
    os.environ.update(LT_LOAD_ONLY="en,es", LT_UPDATE_MODELS="false", LT_FORCE_UPDATE_MODELS="false")
    entrypoint = "/app/scripts/entrypoint.sh"
    os.execv(entrypoint, [entrypoint])
    return 0


if __name__ == "__main__":
    sys.exit(main())
