# SPDX-License-Identifier: Apache-2.0
"""Public certificate guidance for a second device and its reference on the box's screen."""

import hashlib
from html import escape

from starlette.responses import HTMLResponse, Response


HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'none'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


def _page(content: str) -> str:
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Trust your OneMind box</title>
<style>body{{font:1rem/1.5 system-ui;margin:2rem auto;padding:0 1rem;max-width:42rem}}code{{overflow-wrap:anywhere}}</style>
<main><h1>Trust your OneMind box</h1>{content}</main></html>"""


def trust_pages(certificate: bytes, addresses: tuple[str, ...], http_port: int, https_port: int):
    """Build two small ASGI apps from public data alone, with no access to the gateway app."""
    fingerprint = f"<p>Box CA SHA-256 fingerprint<br><code>{hashlib.sha256(certificate).hexdigest()}</code></p>"
    port = "" if http_port == 80 else f":{http_port}"
    http_urls = "".join(f"<li><code>http://{escape(host)}{port}/</code></li>" for host in addresses)
    port = "" if https_port == 443 else f":{https_port}"
    https_urls = [f"https://{escape(host)}{port}/" for host in addresses]
    local_https_urls = "".join(f"<li><code>{url}</code></li>" for url in https_urls)
    https_links = "".join(f'<li><a href="{url}">{url}</a></li>' for url in https_urls)
    local_page = _page(f"""
<p>On another device on this network, type one of these addresses, including <code>http://</code>.</p>
<ul>{http_urls}</ul>
{fingerprint}
<p>Keep this screen open. Compare this fingerprint with the certificate downloaded on the other device
before you add it to that device's trusted certificates.</p>
<p>Once your device trusts the certificate, use one of these HTTPS addresses for setup:</p>
<ul>{local_https_urls}</ul>
<p><a href="/?kiosk=1">Back to OneMind</a></p>""")
    remote_page = _page(f"""
<p>Your box signs its own HTTPS certificate. A new device needs to trust the box’s public certificate
authority (CA) before the browser can open setup or use passkeys.</p>
<ol>
<li>On the box’s own screen, open <strong>Set up on another device</strong> to see its fingerprint.</li>
<li><a href="/ca.crt" download>Download the public box certificate</a>. Compare its SHA-256 fingerprint in
your device’s certificate viewer with the fingerprint on the box. On a computer with OpenSSL you can also
run <code>openssl dgst -sha256 onemind-ca.crt</code>. This HTTP page can be changed by someone on the network,
so use the box’s own screen as the reference.</li>
<li>If the fingerprints match, add the certificate to your device’s or browser’s trusted certificate
authorities. Then use the HTTPS address shown on the box’s own screen. If you still see a certificate warning,
stop before entering a password or setup code.</li>
</ol>
<p>On a Mac, after checking the fingerprint, add the certificate in Keychain Access. Open its Trust
settings and set Secure Sockets Layer (SSL) to Always Trust. Then reopen the browser.</p>
{fingerprint}
<ul>{https_links}</ul>""")

    async def remote(scope, receive, send):
        method, path = scope["method"], scope["path"]
        if method not in ("GET", "HEAD"):
            response = Response(status_code=405, headers={**HEADERS, "Allow": "GET, HEAD"})
        elif path == "/":
            response = HTMLResponse(remote_page, headers=HEADERS)
        elif path == "/ca.crt":
            response = Response(certificate, media_type="application/x-x509-ca-cert",
                                headers={**HEADERS, "Content-Disposition": 'attachment; filename="onemind-ca.crt"'})
        else:
            response = Response(status_code=404, headers=HEADERS)
        if method == "HEAD":
            response.body = b""
        await response(scope, receive, send)

    async def local(scope, receive, send):
        await HTMLResponse(local_page, headers=HEADERS)(scope, receive, send)

    return remote, local
