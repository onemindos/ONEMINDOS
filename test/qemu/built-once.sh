#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Keep the existing shell entry point for image.yml's producer steps.
set -eu
exec python3 -I "$(dirname "$0")/built-once.py" "$@"
