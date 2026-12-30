# SPDX-License-Identifier: Apache-2.0
"""Fetch a pinned place input with Debian curl and a deadline shared by all attempts."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import re
import subprocess
import sys
import time

BACKOFF = (15, 30, 60, 120)
BUDGET = 360
TRANSFER_TIMEOUT = 90
# curl transient HTTP statuses and temporary DNS, connection and transfer errors.
TRANSIENT_HTTP = {"408", "429", "500", "502", "503", "504"}
TRANSIENT_CURL = {5, 6, 7, 18, 28, 52, 55, 56, 92}
HTTP_DATE = re.compile(
    r"(?:[A-Za-z]{3}, [0-9]{2} [A-Za-z]{3} [0-9]{4} [0-9:]{8} GMT"
    r"|[A-Za-z]+, [0-9]{2}-[A-Za-z]{3}-(?P<short_year>[0-9]{2}) [0-9:]{8} GMT"
    r"|[A-Za-z]{3} [A-Za-z]{3} [ 0-9][0-9] [0-9:]{8} [0-9]{4})",
    re.IGNORECASE | re.ASCII,
)


def retry_after(value):
    value = value.strip(" \t")
    if re.fullmatch(r"[0-9]+", value):
        digits = value.lstrip("0") or "0"
        # An arbitrarily large valid delay cannot fit the budget. Reject the
        # retry even if the value exceeds curl's or Python's integer range.
        return int(digits) if len(digits) <= len(str(BUDGET)) else float("inf")
    match = HTTP_DATE.fullmatch(value)
    if match:
        try:
            now = time.time()
            if match["short_year"]:
                # Interpret obsolete two-digit years using HTTP's 50-year window.
                current = datetime.fromtimestamp(now, timezone.utc)
                start, end = match.span("short_year")
                short_year = int(match["short_year"])
                latest_year = current.year + 50
                year = latest_year - (latest_year - short_year) % 100
                value = f"{value[:start]}{year:04d}{value[end:]}"
            date = parsedate_to_datetime(value).replace(tzinfo=timezone.utc)
            if match["short_year"] and date.timetuple()[:6] > (
                current.year + 50, *current.timetuple()[1:6]
            ):
                date = date.replace(year=date.year - 100)
            return max(0, date.timestamp() - now)
        except (ValueError, OverflowError):
            pass
    return 0


def download(url, output):
    deadline = time.monotonic() + BUDGET
    result = 28  # curl timeout if the deadline expires before an attempt
    for delay in (*BACKOFF, None):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            transfer = subprocess.run(
                ["curl", "--disable", "-fsS", "--proto", "=https", "--noproxy", "*",
                 "--max-time", str(TRANSFER_TIMEOUT), "--output", output,
                 "--write-out", "%{http_code}\n%{header_json}", "--url", url],
                stdout=subprocess.PIPE, encoding="utf-8", errors="replace", timeout=remaining,
            )
        except subprocess.TimeoutExpired:
            print("fetch-basemap: place download reached its deadline", file=sys.stderr)
            return 28

        result = transfer.returncode
        if result < 0:
            return 128 - result
        status, _, headers = transfer.stdout.partition("\n")
        if result == 0:
            if status == "200":
                return 0
            print(f"fetch-basemap: unexpected HTTP status {status}", file=sys.stderr)
            return 22
        if delay is None:
            break
        if result == 22:
            if status not in TRANSIENT_HTTP:
                break
            # Curl's write-out reports the response headers as arrays.
            # Use the largest delay if the server sends multiple values.
            try:
                server_delay = max(map(retry_after, json.loads(headers).get("retry-after", [])), default=0)
            except (ValueError, TypeError, AttributeError):
                print("fetch-basemap: invalid curl response metadata", file=sys.stderr)
                break
            delay = max(delay, server_delay)
        elif result not in TRANSIENT_CURL:
            break
        if delay >= deadline - time.monotonic():
            print("fetch-basemap: retry would exceed the place download deadline", file=sys.stderr)
            break
        print(f"fetch-basemap: place download failed (curl {result}), retrying in {delay:.1f} s",
              file=sys.stderr)
        time.sleep(delay)
    return result


if __name__ == "__main__":
    sys.exit(download(*sys.argv[1:]))
