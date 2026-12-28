# SPDX-License-Identifier: Apache-2.0
"""One-use handoffs between the dashboard and one app on the box screen."""
import re
import secrets
from threading import Lock

from starlette.requests import Request
from starlette.responses import HTMLResponse

from .appsession import SealedSession


DASHBOARD_ORIGIN = "http://localhost:8080"
OPEN_PREFIX = "/.onemind/open-app/"
REDEEM_PATH = "/.onemind/screen-app"
APP_HOST = re.compile(r"[a-z0-9][a-z0-9-]{0,62}\.localhost:8080")
CODE = re.compile(rb"code=([A-Za-z0-9_-]{43})")


def dashboard_request(request: Request) -> bool:
    return (request.url.scheme == "http" and request.headers.get("host") == "localhost:8080"
            and request.headers.get("origin") == DASHBOARD_ORIGIN
            and request.headers.get("sec-fetch-site") == "same-origin")


class ScreenAppHandoffs:
    def __init__(self, clock):
        self.clock = clock
        self.lock = Lock()
        self.pending: dict[str, tuple[str, SealedSession, float]] = {}

    def issue(self, host: str, session: SealedSession) -> str | None:
        with self.lock:
            now = self.clock().timestamp()
            self.pending = {code: entry for code, entry in self.pending.items() if entry[2] > now}
            if len(self.pending) >= 1024:
                return None
            code = secrets.token_urlsafe(32)
            self.pending[code] = (host, session, now + 30)
            return code

    def redeem(self, host: str, code: str) -> SealedSession | None:
        with self.lock:
            entry = self.pending.get(code)
            if entry is None or entry[0] != host:
                return None
            del self.pending[code]
            return entry[1] if entry[2] > self.clock().timestamp() else None


def opening_page(host: str) -> HTMLResponse:
    """A top-level, dashboard-origin form can deliver a code without putting it in its URL."""
    nonce = secrets.token_urlsafe(16)
    return HTMLResponse(f"""<!doctype html><meta charset="utf-8"><title>Opening app</title>
<p id="status" role="status">Opening app…</p>
<form method="post" action="http://{host}{REDEEM_PATH}">
<input type="hidden" name="code"></form>
<script nonce="{nonce}">
(async () => {{
    const csrf = document.cookie.match(/(?:^|;\\s*)(?:__Host-)?onemind_csrf=([^;]+)/)?.[1];
    if (!csrf) throw new Error();
    const response = await fetch('/v1/auth/app-session', {{
        method: 'POST',
        headers: {{'OneMind-CSRF': csrf, 'X-OneMind-Screen-App': '{host}'}}
    }});
    const code = response.headers.get('X-OneMind-App-Handoff');
    if (!response.ok || !/^[A-Za-z0-9_-]{{43}}$/.test(code ?? '')) throw new Error();
    const title = response.headers.get('X-OneMind-App-Name');
    if (title) document.title = decodeURIComponent(title);
    const form = document.forms[0];
    form.elements.namedItem('code').value = code;
    form.submit();
}})().catch(() => {{
    document.getElementById('status').textContent = 'OneMind could not open the app. Close this window and try again.';
}});
</script>""", headers={
        "Cache-Control": "no-store",
        "Referrer-Policy": "strict-origin",
        "X-Content-Type-Options": "nosniff",
        "Cross-Origin-Opener-Policy": "same-origin",
        "Content-Security-Policy": (
            f"default-src 'none'; script-src 'nonce-{nonce}'; connect-src 'self'; "
            f"frame-ancestors 'none'; base-uri 'none'; form-action http://{host}"
        ),
    })
