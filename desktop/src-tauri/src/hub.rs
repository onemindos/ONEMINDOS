// SPDX-License-Identifier: Apache-2.0
//! The hub window (Lane H, H2 first slice): the box's own dashboard inside the app, reached only
//! through the app's pinned connection.
//!
//! A web view trusts the system's certificate store, not the box CA the app pinned at join, and it
//! cannot be told to pin. So the window never talks to the box itself. It loads
//! `onemind-box://localhost/` (a custom scheme of this app) and this module answers every request
//! of that scheme by forwarding it over `join::pinned_client`, the same client every other call
//! uses. The box's page and the dashboard's API calls therefore share one origin, as they do in a
//! browser, and a box that does not present its pinned certificate is simply unreachable.
//!
//! Single sign-on (H2b). The window is never asked to sign in again: the app already holds this person's
//! access and refresh tokens in the keychain. The page is told it has a session with a placeholder
//! (`SSO_PLACEHOLDER`, set by `sso_script` before the page runs); `forward` swaps the placeholder for the
//! current real access token on every request, and lib.rs renews it with the refresh token when the box
//! says 401. The real token never enters the page.
//!
//! Live updates (H2f). A custom scheme answers whole bodies only, so the dashboard's `GET /v1/events`
//! stream is answered as a long poll: `poll_stream` waits on the box's own stream (over the same pinned
//! client) until events arrive or twenty seconds pass, returns the complete events it has plus
//! `retry: 300`, and ends. The dashboard's client (`sdk/ts/src/events.ts`) reconnects after the retry
//! time with `Last-Event-ID`, which `forward` passes on, so no event is skipped.
//!
//! Passkey approvals stay in the browser (`open_approvals`), because WebAuthn needs the box's real
//! origin. The window has no Tauri permissions at all (capabilities/default.json names only `main`), so
//! a page from the box cannot call any app command.

use std::collections::BTreeMap;
use std::sync::Mutex;
use tauri::http::{header, HeaderMap, HeaderValue, Method, Request, Response, StatusCode};
use tauri::Url;

pub const SCHEME: &str = "onemind-box";
/// What the page believes its access token is (dashboard `session.tsx` keeps it in sessionStorage as
/// `onemind.token`). Not a secret: `forward` replaces it with the real token.
pub const SSO_PLACEHOLDER: &str = "desktop-sso";
/// How long one event poll waits for the box before it answers with nothing new.
const POLL_WAIT: std::time::Duration = std::time::Duration::from_secs(20);
/// After the first event, how long to collect more so a burst arrives in one answer.
const POLL_BURST: std::time::Duration = std::time::Duration::from_millis(100);
/// The reconnect delay the page's event client is told to use, in milliseconds.
const POLL_RETRY_MS: u32 = 300;
const POLL_MAX: usize = 256 * 1024;
pub const LABEL: &str = "hub";
/// Largest body forwarded either way.
pub const MAX_BODY: usize = 64 * 1024 * 1024;

/// The address the window loads. Windows serves custom schemes as `http://<scheme>.localhost`.
pub fn window_url() -> String {
    if cfg!(windows) { format!("http://{SCHEME}.localhost/") } else { format!("{SCHEME}://localhost/") }
}

/// The dashboard path of an app deep link: `onemind://app/<id>/<route>` is `/apps/<id>/<route>`
/// (dashboard `lib/appLinks.ts`, #617). Only plain words pass: an id of lower-case letters, digits and
/// dashes, and at most eight route segments of plain characters, so a link can carry no scheme, host,
/// query or `..`. Anything else gives `None` and nothing is opened.
pub fn link_path(link: &str) -> Option<String> {
    let rest = link.strip_prefix("onemind://app/")?;
    let rest = rest.split(['?', '#']).next().unwrap_or_default();
    let mut parts = rest.split('/').filter(|p| !p.is_empty());
    let id = parts.next()?;
    let id_ok = id.len() <= 59
        && !id.starts_with('-')
        && !id.ends_with('-')
        && id.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-');
    let route: Vec<&str> = parts.collect();
    let seg_ok = |p: &&str| {
        p.len() <= 64
            && p.chars().next().is_some_and(|c| c.is_ascii_alphanumeric())
            && p.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'))
            && !p.contains("..")
    };
    (id_ok && route.len() <= 8 && route.iter().all(seg_ok)).then(|| {
        let mut path = format!("/apps/{id}");
        for r in route {
            path.push('/');
            path.push_str(r);
        }
        path
    })
}

/// Script that moves the open dashboard to `path` without a reload (react-router listens to
/// `popstate`). `path` comes from `link_path`; it is embedded as a JSON string all the same.
pub fn goto_script(path: &str) -> String {
    let p = serde_json::to_string(path).unwrap_or_else(|_| "\"/\"".into());
    format!("history.pushState(null, '', {p}); window.dispatchEvent(new PopStateEvent('popstate'));")
}

/// Focuses the dashboard's run bar (`RunBar.tsx`, the Ask and command bar).
pub const RUNBAR_SCRIPT: &str = "document.getElementById('dsk-runbar-input')?.focus()";

/// Script that presses the dashboard's own `Alt+<n>` Space shortcut (dashboard keymap id `workspace-<n>`),
/// so the native menu and the key run one action. It is sent to the page body, which is not a text field.
/// Only 1 to 9 give a script.
pub fn space_script(n: u8) -> Option<String> {
    (1..=9).contains(&n).then(|| {
        format!("document.body.dispatchEvent(new KeyboardEvent('keydown', {{ code: 'Digit{n}', key: '{n}', altKey: true, bubbles: true, cancelable: true }}))")
    })
}

/// The window may only stay on its own scheme; every other address (a link out of the page) is
/// refused rather than loaded without the pin.
pub fn allowed_navigation(u: &Url) -> bool {
    match (u.scheme(), u.host_str()) {
        (s, Some("localhost")) if s == SCHEME => true,
        ("http", Some(h)) => h == format!("{SCHEME}.localhost"),
        _ => false,
    }
}

/// Box URL for a request path: the path must be one `/…` on the box (no `//host`, no backslash or
/// control character), so the request cannot be steered to another host.
pub fn target(base: &str, path_and_query: &str) -> Option<String> {
    let p = path_and_query;
    let ok = p.starts_with('/') && !p.starts_with("//") && p.len() <= 4096 && !p.contains('\\') && !p.chars().any(char::is_control);
    ok.then(|| format!("{base}{p}"))
}

/// Script run before the page: gives the dashboard a session, so it does not show its sign-in screen.
pub fn sso_script() -> String {
    format!("try {{ window.sessionStorage.setItem('onemind.token', '{SSO_PLACEHOLDER}'); }} catch (e) {{}}")
}

fn request_header_ok(name: &str) -> bool {
    matches!(
        name,
        "accept" | "accept-language" | "content-type" | "authorization" | "if-none-match" | "if-modified-since" | "range" | "last-event-id"
    ) || name.starts_with("x-onemind")
        || name.starts_with("x-csrf")
}

fn response_header_ok(name: &str) -> bool {
    !(matches!(
        name,
        "connection"
            | "keep-alive"
            | "transfer-encoding"
            | "content-length"
            | "te"
            | "trailer"
            | "upgrade"
            | "strict-transport-security"
            | "set-cookie"
            | "location"
            | "content-security-policy-report-only"
    ) || name.starts_with("proxy-"))
}

/// A request that wants an event stream cannot be answered by a custom scheme.
pub fn wants_stream(h: &HeaderMap) -> bool {
    h.get(header::ACCEPT).and_then(|v| v.to_str().ok()).is_some_and(|v| v.contains("text/event-stream"))
}

/// A redirect to the box's own address becomes a path on the window's scheme; one to anywhere
/// else is dropped (the window stays on the box).
pub fn rewrite_location(base: &str, loc: &str) -> Option<String> {
    if loc.starts_with('/') && !loc.starts_with("//") {
        return Some(loc.to_string());
    }
    let rest = loc.strip_prefix(base)?;
    (rest.is_empty() || rest.starts_with('/') || rest.starts_with('?')).then(|| if rest.is_empty() { "/".to_string() } else { rest.to_string() })
}

/// The box's cookies kept on the Rust side, because the box sets `__Host-` and `Secure` cookies
/// that a web view will not store for a custom scheme. The jar sends them back on every request;
/// the page still gets a copy with `Secure` and `Domain` removed (so the double-submit CSRF
/// cookie that the dashboard reads can exist where the web view allows it).
#[derive(Default)]
pub struct Jar(Mutex<BTreeMap<String, String>>);

impl Jar {
    pub fn clear(&self) {
        self.0.lock().unwrap().clear();
    }

    /// Learn from one `Set-Cookie` line: store `name=value`, or forget it when it expires.
    pub fn learn(&self, set_cookie: &str) {
        let mut parts = set_cookie.split(';').map(str::trim);
        let Some((name, value)) = parts.next().and_then(|nv| nv.split_once('=')) else { return };
        let gone = value.is_empty()
            || parts.any(|p| {
                let l = p.to_ascii_lowercase();
                l == "max-age=0" || l.starts_with("max-age=-")
            });
        let mut jar = self.0.lock().unwrap();
        if gone {
            jar.remove(name);
        } else {
            jar.insert(name.to_string(), value.to_string());
        }
    }

    /// The `Cookie` header to send: what the page sent, overridden by the jar.
    pub fn header(&self, from_page: Option<&str>) -> Option<String> {
        let mut all: BTreeMap<String, String> = BTreeMap::new();
        for pair in from_page.unwrap_or_default().split(';') {
            if let Some((k, v)) = pair.trim().split_once('=') {
                all.insert(k.to_string(), v.to_string());
            }
        }
        all.extend(self.0.lock().unwrap().iter().map(|(k, v)| (k.clone(), v.clone())));
        (!all.is_empty()).then(|| all.iter().map(|(k, v)| format!("{k}={v}")).collect::<Vec<_>>().join("; "))
    }
}

/// A `Set-Cookie` as the page may keep it: no `Secure`, no `Domain`, `SameSite=None` as `Lax`.
pub fn cookie_for_page(c: &str) -> String {
    c.split(';')
        .map(str::trim)
        .filter(|p| !p.is_empty())
        .filter_map(|p| {
            let l = p.to_ascii_lowercase();
            if l == "secure" || l.starts_with("domain=") {
                None
            } else if l == "samesite=none" {
                Some("SameSite=Lax".to_string())
            } else {
                Some(p.to_string())
            }
        })
        .collect::<Vec<_>>()
        .join("; ")
}

pub fn plain(status: u16, text: &str) -> Response<Vec<u8>> {
    Response::builder()
        .status(status)
        .header(header::CONTENT_TYPE, "text/plain; charset=utf-8")
        .body(text.as_bytes().to_vec())
        .expect("static response")
}

/// True when `buf` holds at least one complete event (a block ended by a blank line that has data).
pub fn has_event(buf: &[u8]) -> bool {
    String::from_utf8_lossy(complete_part(buf)).lines().any(|l| l.starts_with("data:"))
}

/// The bytes of `buf` up to and including its last blank line: whole events only, never a cut one.
/// Both `\n\n` and `\r\n\r\n` end a block.
pub fn complete_part(buf: &[u8]) -> &[u8] {
    let lf = buf.windows(2).rposition(|w| w == b"\n\n").map(|i| i + 2);
    let crlf = buf.windows(4).rposition(|w| w == b"\r\n\r\n").map(|i| i + 4);
    &buf[..lf.max(crlf).unwrap_or(0)]
}

/// The answer to one event poll: the complete events collected, or a comment when there were none,
/// then the reconnect hint.
pub fn poll_body(collected: &[u8]) -> Vec<u8> {
    let mut out = complete_part(collected).to_vec();
    if out.is_empty() {
        out.extend_from_slice(b": idle\n\n");
    }
    out.extend_from_slice(format!("retry: {POLL_RETRY_MS}\n\n").as_bytes());
    out
}

/// Wait on the box's event stream for events (see the module notes) and answer once.
async fn poll_stream(rb: reqwest::RequestBuilder) -> Response<Vec<u8>> {
    let mut resp = match rb.send().await {
        Ok(r) => r,
        Err(_) => return plain(502, "unreachable"),
    };
    if !resp.status().is_success() {
        return plain(resp.status().as_u16(), "stream_unavailable");
    }
    let mut buf: Vec<u8> = Vec::new();
    let deadline = tokio::time::Instant::now() + POLL_WAIT;
    let mut burst: Option<tokio::time::Instant> = None;
    while buf.len() < POLL_MAX {
        let until = burst.unwrap_or(deadline).min(deadline);
        match tokio::time::timeout_at(until, resp.chunk()).await {
            Ok(Ok(Some(chunk))) => {
                buf.extend_from_slice(&chunk);
                if burst.is_none() && has_event(&buf) {
                    burst = Some(tokio::time::Instant::now() + POLL_BURST);
                }
            }
            _ => break,
        }
    }
    Response::builder()
        .status(200)
        .header(header::CONTENT_TYPE, "text/event-stream")
        .header(header::CACHE_CONTROL, "no-store")
        .body(poll_body(&buf))
        .unwrap_or_else(|_| plain(502, "bad_response"))
}

/// Answer one request of the window by forwarding it to the box over `http` (the pinned client; a
/// stream client for an event poll). `auth` is the current real access token: it replaces whatever
/// `Authorization` the page sent (the placeholder), and is absent only when the keychain has none.
pub async fn forward(http: &reqwest::Client, base: &str, jar: &Jar, auth: Option<&str>, req: &Request<Vec<u8>>) -> Response<Vec<u8>> {
    let pq = req.uri().path_and_query().map(|p| p.as_str()).unwrap_or("/");
    let Some(url) = target(base, pq) else { return plain(400, "bad_path") };
    if req.body().len() > MAX_BODY {
        return plain(413, "too_large");
    }
    let method = req.method().clone();
    let mut rb = http.request(method.clone(), &url);
    for (k, v) in req.headers() {
        if request_header_ok(k.as_str()) && !(auth.is_some() && k == header::AUTHORIZATION) {
            rb = rb.header(k, v);
        }
    }
    if let Some(a) = auth {
        rb = rb.bearer_auth(a);
    }
    let page_cookie = req.headers().get(header::COOKIE).and_then(|v| v.to_str().ok());
    if let Some(c) = jar.header(page_cookie) {
        rb = rb.header(header::COOKIE, c);
    }
    if method != Method::GET && method != Method::HEAD {
        // The window and the box are one origin as far as the page is concerned.
        rb = rb.header(header::ORIGIN, base).header(header::REFERER, format!("{base}/"));
    }
    if !req.body().is_empty() {
        rb = rb.body(req.body().clone());
    }
    if wants_stream(req.headers()) {
        return poll_stream(rb).await;
    }
    let resp = match rb.send().await {
        Ok(r) => r,
        Err(_) => return plain(502, "unreachable"),
    };
    if resp.content_length().is_some_and(|n| n > MAX_BODY as u64) {
        return plain(502, "too_large");
    }
    let status = resp.status();
    let mut out = Response::builder().status(status);
    for (k, v) in resp.headers() {
        if response_header_ok(k.as_str()) {
            out = out.header(k, v);
        }
    }
    for v in resp.headers().get_all(header::SET_COOKIE) {
        if let Ok(line) = v.to_str() {
            jar.learn(line);
            if let Ok(hv) = HeaderValue::from_str(&cookie_for_page(line)) {
                out = out.header(header::SET_COOKIE, hv);
            }
        }
    }
    if let Some(loc) = resp.headers().get(header::LOCATION).and_then(|v| v.to_str().ok()) {
        match rewrite_location(base, loc) {
            Some(l) => out = out.header(header::LOCATION, l),
            None => return plain(502, "redirect_refused"),
        }
    }
    let body = match resp.bytes().await {
        Ok(b) if b.len() <= MAX_BODY => b.to_vec(),
        _ => return plain(502, "unreachable"),
    };
    out.body(body).unwrap_or_else(|_| plain(502, "bad_response"))
}


#[cfg(test)]
mod tests {
    use super::*;

    const BASE: &str = "https://onemind.local:8443";

    #[test]
    fn requests_stay_on_the_box() {
        assert_eq!(target(BASE, "/v1/me?x=1").as_deref(), Some("https://onemind.local:8443/v1/me?x=1"));
        for bad in ["", "v1/me", "//evil.example/x", "/a\\b", "/a\nb", "@evil.example/"] {
            assert_eq!(target(BASE, bad), None, "{bad:?}");
        }
        assert_eq!(target(BASE, &format!("/{}", "a".repeat(5000))), None);
    }

    #[test]
    fn the_window_may_only_load_its_own_scheme() {
        let u = |s: &str| Url::parse(s).unwrap();
        assert!(allowed_navigation(&u("onemind-box://localhost/apps")));
        assert!(allowed_navigation(&u("http://onemind-box.localhost/apps")));
        assert!(!allowed_navigation(&u("https://example.com/")));
        assert!(!allowed_navigation(&u("http://localhost/")));
        assert!(!allowed_navigation(&u("onemind-box://evil/")));
        assert!(!allowed_navigation(&u("file:///etc/passwd")));
    }

    #[test]
    fn app_links_become_dashboard_paths() {
        assert_eq!(link_path("onemind://app/notes").as_deref(), Some("/apps/notes"));
        assert_eq!(link_path("onemind://app/files/open/").as_deref(), Some("/apps/files/open"));
        assert_eq!(link_path("onemind://app/calendar/event/42?x=1#y").as_deref(), Some("/apps/calendar/event/42"));
        for bad in [
            "",
            "https://evil.example/",
            "onemind://app/",
            "onemind://app/Notes",
            "onemind://app/-a",
            "onemind://app/a/..",
            "onemind://app/a/b..c",
            "onemind://app/a/%2e%2e",
            "onemind://app/a//b/@evil",
            "onemind://app/a/b/c/d/e/f/g/h/i/j",
            "onemind://space/1",
        ] {
            assert_eq!(link_path(bad), None, "{bad:?}");
        }
    }

    #[test]
    fn space_keys_cover_one_to_nine_only() {
        assert!(space_script(1).unwrap().contains("code: 'Digit1'"));
        assert!(space_script(9).unwrap().contains("altKey: true"));
        for n in [0, 10, 255] {
            assert_eq!(space_script(n), None, "{n}");
        }
    }

    #[test]
    fn an_event_stream_request_is_recognised() {
        let mut h = HeaderMap::new();
        assert!(!wants_stream(&h));
        h.insert(header::ACCEPT, HeaderValue::from_static("text/event-stream"));
        assert!(wants_stream(&h));
    }

    #[test]
    fn a_poll_answers_whole_events_only() {
        let two = b"id: 7\ndata: {\"type\":\"a\"}\n\nid: 8\ndata: {\"type\":\"b\"}\n\nid: 9\ndata: {\"ty";
        assert_eq!(complete_part(two), &two[..two.len() - "id: 9\ndata: {\"ty".len()]);
        assert!(has_event(two));
        assert_eq!(complete_part(b"id: 1\r\ndata: x\r\n\r\ntail"), b"id: 1\r\ndata: x\r\n\r\n");
        assert_eq!(complete_part(b"no boundary yet"), b"");
        assert_eq!(complete_part(b""), b"");
    }

    #[test]
    fn keepalive_comments_are_not_events() {
        assert!(!has_event(b": keepalive\n\n"));
        assert!(!has_event(b"retry: 1000\n\n"));
        assert!(!has_event(b"data: half"));
        assert!(has_event(b": keepalive\n\ndata: {}\n\n"));
    }

    #[test]
    fn the_poll_body_always_carries_the_reconnect_hint() {
        let with = poll_body(b"id: 1\ndata: {}\n\nid: 2\nda");
        assert_eq!(String::from_utf8(with).unwrap(), "id: 1\ndata: {}\n\nretry: 300\n\n");
        let idle = String::from_utf8(poll_body(b"")).unwrap();
        assert_eq!(idle, ": idle\n\nretry: 300\n\n");
        assert!(!has_event(idle.as_bytes()), "an idle poll delivers no event");
    }

    #[test]
    fn the_page_is_given_a_placeholder_session_never_a_token() {
        let s = sso_script();
        assert!(s.contains("onemind.token") && s.contains(SSO_PLACEHOLDER));
        assert!(!s.contains("Bearer") && !s.contains("ses_"));
        assert!(request_header_ok("last-event-id"));
    }

    #[test]
    fn redirects_stay_on_the_box() {
        assert_eq!(rewrite_location(BASE, "/login").as_deref(), Some("/login"));
        assert_eq!(rewrite_location(BASE, "https://onemind.local:8443/apps?a=1").as_deref(), Some("/apps?a=1"));
        assert_eq!(rewrite_location(BASE, "https://onemind.local:8443").as_deref(), Some("/"));
        assert_eq!(rewrite_location(BASE, "https://onemind.local:84431/x"), None);
        assert_eq!(rewrite_location(BASE, "https://evil.example/"), None);
        assert_eq!(rewrite_location(BASE, "//evil.example/"), None);
    }

    #[test]
    fn page_cookie_loses_secure_and_domain() {
        assert_eq!(
            cookie_for_page("__Host-onemind_csrf=abc; Path=/; Secure; SameSite=None; Domain=onemind.local; Max-Age=60"),
            "__Host-onemind_csrf=abc; Path=/; SameSite=Lax; Max-Age=60"
        );
    }

    #[test]
    fn the_jar_keeps_secure_cookies_and_forgets_expired_ones() {
        let j = Jar::default();
        assert_eq!(j.header(None), None);
        j.learn("__Host-onemind_session=s1; Path=/; Secure; HttpOnly");
        j.learn("other=1; Path=/");
        assert_eq!(j.header(None).as_deref(), Some("__Host-onemind_session=s1; other=1"));
        // The page's own cookie is kept; the jar wins on a clash.
        assert_eq!(j.header(Some("a=1; other=9")).as_deref(), Some("__Host-onemind_session=s1; a=1; other=1"));
        j.learn("other=; Path=/; Max-Age=0");
        j.learn("__Host-onemind_session=x; Max-Age=0");
        assert_eq!(j.header(None), None);
        j.learn("s=1");
        j.clear();
        assert_eq!(j.header(None), None);
    }

    #[test]
    fn only_listed_headers_cross_over() {
        assert!(request_header_ok("content-type") && request_header_ok("x-onemind-client") && request_header_ok("x-csrf-token"));
        assert!(!request_header_ok("host") && !request_header_ok("origin") && !request_header_ok("cookie"));
        assert!(response_header_ok("content-type") && response_header_ok("etag"));
        assert!(!response_header_ok("set-cookie") && !response_header_ok("content-length") && !response_header_ok("location"));
    }

    /// A one-connection stand-in for the box on loopback: records the request head, answers `reply`, and
    /// keeps the connection open for `hold` before closing (as a live event stream does).
    fn box_stub(reply: &'static str, hold: std::time::Duration) -> (String, std::sync::mpsc::Receiver<String>) {
        use std::io::{Read, Write};
        let l = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let base = format!("http://{}", l.local_addr().unwrap());
        let (tx, rx) = std::sync::mpsc::channel();
        std::thread::spawn(move || {
            let (mut s, _) = l.accept().unwrap();
            let mut head = vec![0u8; 4096];
            let n = s.read(&mut head).unwrap();
            tx.send(String::from_utf8_lossy(&head[..n]).to_lowercase()).unwrap();
            s.write_all(reply.as_bytes()).unwrap();
            s.flush().unwrap();
            std::thread::sleep(hold);
        });
        (base, rx)
    }

    fn run<F: std::future::Future>(f: F) -> F::Output {
        tokio::runtime::Builder::new_current_thread().enable_all().build().unwrap().block_on(f)
    }

    #[test]
    fn the_placeholder_is_swapped_for_the_real_token_on_the_way_out() {
        let (base, seen) = box_stub("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}", std::time::Duration::ZERO);
        let req = Request::builder()
            .uri("/v1/me")
            .header(header::AUTHORIZATION, format!("Bearer {SSO_PLACEHOLDER}"))
            .body(Vec::new())
            .unwrap();
        let resp = run(forward(&reqwest::Client::new(), &base, &Jar::default(), Some("real-access-token"), &req));
        assert_eq!(resp.status(), 200);
        let head = seen.recv().unwrap();
        assert!(head.contains("authorization: bearer real-access-token"), "{head}");
        assert!(!head.contains(SSO_PLACEHOLDER), "the placeholder must not reach the box: {head}");
        assert_eq!(head.matches("authorization:").count(), 1);
    }

    #[test]
    fn without_a_stored_token_the_page_header_goes_on_and_the_box_decides() {
        let (base, seen) = box_stub("HTTP/1.1 401 Unauthorized\r\nContent-Length: 0\r\nConnection: close\r\n\r\n", std::time::Duration::ZERO);
        let req = Request::builder().uri("/v1/me").header(header::AUTHORIZATION, "Bearer from-page").body(Vec::new()).unwrap();
        let resp = run(forward(&reqwest::Client::new(), &base, &Jar::default(), None, &req));
        assert_eq!(resp.status(), 401);
        assert!(seen.recv().unwrap().contains("authorization: bearer from-page"));
    }

    #[test]
    fn an_event_poll_returns_the_events_at_once_and_resumes_from_the_page_id() {
        let events = "HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n\r\nid: 7\ndata: {\"type\":\"action.created\"}\n\nid: 8\ndata: {\"type\":\"alert.opened\"}\n\nid: 9\ndata: {\"ty";
        let (base, seen) = box_stub(events, std::time::Duration::from_secs(3));
        let req = Request::builder()
            .uri("/v1/events")
            .header(header::ACCEPT, "text/event-stream")
            .header("last-event-id", "6")
            .body(Vec::new())
            .unwrap();
        let started = std::time::Instant::now();
        let resp = run(forward(&reqwest::Client::new(), &base, &Jar::default(), Some("t"), &req));
        assert!(started.elapsed() < std::time::Duration::from_secs(2), "events must not wait for the stream to end");
        assert_eq!(resp.status(), 200);
        assert_eq!(resp.headers()[header::CONTENT_TYPE], "text/event-stream");
        let body = String::from_utf8(resp.into_body()).unwrap();
        assert!(body.starts_with("id: 7\n") && body.contains("id: 8\n") && !body.contains("id: 9"), "{body}");
        assert!(body.ends_with("retry: 300\n\n"));
        assert!(seen.recv().unwrap().contains("last-event-id: 6"), "the page's resume point reaches the box");
    }

    #[test]
    fn an_event_poll_refused_by_the_box_keeps_its_status() {
        let (base, _seen) = box_stub("HTTP/1.1 401 Unauthorized\r\nContent-Length: 0\r\nConnection: close\r\n\r\n", std::time::Duration::ZERO);
        let req = Request::builder().uri("/v1/events").header(header::ACCEPT, "text/event-stream").body(Vec::new()).unwrap();
        let resp = run(forward(&reqwest::Client::new(), &base, &Jar::default(), Some("stale"), &req));
        assert_eq!(resp.status(), 401, "lib.rs renews the token on 401 and asks again");
    }
}
