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
//! What it does not do (first slice): it does not forward `text/event-stream` requests (a custom
//! scheme answers whole bodies only; the dashboard falls back to its own refresh), and passkey
//! approvals stay in the browser (`open_approvals`), because WebAuthn needs the box's real origin.
//! The window has no Tauri permissions at all (capabilities/default.json names only `main`), so
//! a page from the box cannot call any app command.

use std::collections::BTreeMap;
use std::sync::Mutex;
use tauri::http::{header, HeaderMap, HeaderValue, Method, Request, Response, StatusCode};
use tauri::Url;

pub const SCHEME: &str = "onemind-box";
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

fn request_header_ok(name: &str) -> bool {
    matches!(
        name,
        "accept" | "accept-language" | "content-type" | "authorization" | "if-none-match" | "if-modified-since" | "range"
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

/// Answer one request of the window by forwarding it to the box over `http` (the pinned client).
pub async fn forward(http: &reqwest::Client, base: &str, jar: &Jar, req: Request<Vec<u8>>) -> Response<Vec<u8>> {
    if wants_stream(req.headers()) {
        return plain(503, "stream_unavailable");
    }
    let pq = req.uri().path_and_query().map(|p| p.as_str()).unwrap_or("/");
    let Some(url) = target(base, pq) else { return plain(400, "bad_path") };
    if req.body().len() > MAX_BODY {
        return plain(413, "too_large");
    }
    let method = req.method().clone();
    let mut rb = http.request(method.clone(), &url);
    for (k, v) in req.headers() {
        if request_header_ok(k.as_str()) {
            rb = rb.header(k, v);
        }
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
    fn event_streams_are_not_forwarded() {
        let mut h = HeaderMap::new();
        assert!(!wants_stream(&h));
        h.insert(header::ACCEPT, HeaderValue::from_static("text/event-stream"));
        assert!(wants_stream(&h));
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
}
