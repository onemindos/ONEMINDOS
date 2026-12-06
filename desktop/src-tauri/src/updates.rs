// SPDX-License-Identifier: Apache-2.0
//! Desktop app updates, served from the owner's own box (founder decision 2026-12-02 #5; docs/UPDATER.md §3 C;
//! CLIENT-12). The rules, in the order they matter:
//!
//! 1. **Signature first.** `tauri-plugin-updater` verifies the Ed25519 (minisign) signature of the
//!    download against the public key in `tauri.conf.json` and refuses the file otherwise. The box
//!    never signs: it can hold an update back, never forge one.
//! 2. **Newer only.** The plugin's default comparison: only a greater version is offered.
//! 3. **Ask, then install.** `update_check` only *looks*; nothing downloads until the person clicks
//!    "Install and restart" in the popover, which calls `update_install`. There is no silent path.
//! 4. **Only the box, only pinned.** The one place asked is the joined box
//!    (`GET /v1/desktop/update/<channel>/<platform>`, core/onemind_core/routers/desktop_updates.py),
//!    over a client that trusts only that box's CA, on the path in use. The download URL the box
//!    names is moved onto that same box address (`on_box`): only its path is kept, and only a path
//!    under the box's update files. No web page or setting can point the updater anywhere else.
//! 5. **Off until the key exists.** While `tauri.conf.json` still holds the placeholder public key
//!    (the update-signing key is made in the key ceremony, Step 5) the check reports
//!    `configured: false` with the note `key_missing`, and the popover says so plainly.

use serde::Serialize;
use std::net::SocketAddr;
use std::sync::Mutex;
use tauri::{AppHandle, Manager};
use tauri_plugin_updater::{Update, UpdaterExt};

/// Written into `tauri.conf.json` until the founder runs `tauri signer generate` (desktop/README.md).
pub const PLACEHOLDER_PUBKEY: &str = "REPLACE_WITH_TAURI_SIGNER_PUBLIC_KEY";

pub const CHECK_PATH: &str = "/v1/desktop/update";
pub const FILES_PREFIX: &str = "/v1/desktop/update/files/";
/// The box's own TLS name on the domain and relay paths (path.rs, H1b): resolved to `dial` there.
pub const AWAY_TLS_NAME: &str = "hub.onemind.internal";

/// The box the app updates from: the address in use, its pinned CA and the person's token.
#[derive(Clone)]
pub struct Source {
    pub name: String,
    pub base: String,
    pub ca_der: Vec<u8>,
    /// The addresses the base's name connects to: the away addresses on the domain and relay paths, the
    /// LAN hint on the home path when the box's name did not answer (empty: resolve the name normally).
    pub dial: Vec<SocketAddr>,
    pub token: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Channel {
    Stable,
    Dev,
}

/// A development build (`0.2.0-dev.3`) follows the dev channel, like the OS image; every other
/// version follows stable. Build metadata (`+abc`) is ignored.
pub fn channel_for(version: &str) -> Channel {
    let pre = version.split('+').next().unwrap_or("").split_once('-').map(|(_, p)| p).unwrap_or("");
    if pre.split('.').next() == Some("dev") {
        Channel::Dev
    } else {
        Channel::Stable
    }
}

impl Channel {
    pub fn word(self) -> &'static str {
        match self {
            Channel::Stable => "stable",
            Channel::Dev => "dev",
        }
    }
}

/// The check address on the box: `{{target}}` is the plugin's `<os>-<arch>` (darwin-aarch64, ...).
pub fn endpoint_for(base: &str, c: Channel) -> Option<String> {
    let url = format!("{}{CHECK_PATH}/{}/{{{{target}}}}", base.trim_end_matches('/'), c.word());
    endpoint_ok(&url).then_some(url)
}

/// The download the box named, moved onto the box address in use: the path only, under the update files.
pub fn on_box(download: &url::Url, base: &str) -> Option<url::Url> {
    let path = download.path();
    let name = path.strip_prefix(FILES_PREFIX)?;
    let part_ok = |p: &str| !p.is_empty() && !p.starts_with('.') && p.bytes().all(|c| c.is_ascii_alphanumeric() || b"._+-".contains(&c));
    let safe = matches!(name.split_once('/'), Some((c, f)) if part_ok(c) && part_ok(f)) && download.query().is_none();
    if !safe || !endpoint_ok(base) {
        return None;
    }
    url::Url::parse(&format!("{}{path}", base.trim_end_matches('/'))).ok()
}

/// HTTPS only, no credentials in the URL.
pub fn endpoint_ok(url: &str) -> bool {
    url::Url::parse(url).is_ok_and(|u| u.scheme() == "https" && u.username().is_empty() && u.password().is_none() && u.host_str().is_some())
}

/// True when a real key is configured (not empty, not the placeholder).
pub fn key_configured(pubkey: Option<&str>) -> bool {
    pubkey.map(str::trim).is_some_and(|k| !k.is_empty() && k != PLACEHOLDER_PUBKEY)
}

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Offer {
    pub version: String,
    pub current: String,
    pub notes: Option<String>,
    pub date: Option<String>,
}

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Check {
    pub configured: bool,
    pub channel: Channel,
    pub current: String,
    pub available: Option<Offer>,
    /// The box the updates come from, by name.
    pub source: Option<String>,
    /// Why there is nothing to look at: `key_missing` (no update-signing key yet) or `no_box`.
    pub note: Option<&'static str>,
}

/// The update found by the last check, kept so the install click installs exactly what was shown.
#[derive(Default)]
pub struct Pending(Mutex<Option<Update>>);

fn pubkey(app: &AppHandle) -> Option<String> {
    app.config().plugins.0.get("updater")?.get("pubkey")?.as_str().map(str::to_string)
}

pub async fn check(app: &AppHandle, pending: &Pending, src: Option<Source>) -> Result<Check, String> {
    let current = app.package_info().version.to_string();
    let channel = channel_for(&current);
    let configured = key_configured(pubkey(app).as_deref());
    let mut out = Check { configured, channel, current: current.clone(), available: None, source: src.as_ref().map(|s| s.name.clone()), note: None };
    if !configured {
        out.note = Some("key_missing");
        return Ok(out);
    }
    let Some(src) = src else {
        out.note = Some("no_box");
        return Ok(out);
    };
    let endpoint = endpoint_for(&src.base, channel).ok_or_else(|| "update_endpoint_refused".to_string())?;
    let url = url::Url::parse(&endpoint).map_err(|_| "update_endpoint_refused".to_string())?;
    let cert = reqwest::Certificate::from_der(&src.ca_der).map_err(|_| "ca_invalid".to_string())?;
    let dial = src.dial.clone();
    // The name in the base (the away name, or the box's .local name over its LAN hint) connects to `dial`.
    let dial_host = crate::path::host_port(&src.base).map(|(h, _)| h).unwrap_or_else(|| AWAY_TLS_NAME.to_string());
    let updater = app
        .updater_builder()
        .endpoints(vec![url])
        .and_then(|b| b.header("authorization", format!("Bearer {}", src.token)))
        .and_then(|b| b.header(crate::api::API_VERSION_HEADER, "1"))
        .map_err(|_| "update_endpoint_refused".to_string())?
        .no_proxy()
        .configure_client(move |b| {
            let b = b.tls_certs_only([cert.clone()]).https_only(true).redirect(reqwest::redirect::Policy::none());
            if dial.is_empty() { b } else { b.resolve_to_addrs(&dial_host, &dial) }
        })
        .build()
        .map_err(|e| e.to_string())?;
    let found = match updater.check().await.map_err(|_| "update_check_failed".to_string())? {
        Some(mut u) => {
            u.download_url = on_box(&u.download_url, &src.base).ok_or_else(|| "update_download_refused".to_string())?;
            Some(u)
        }
        None => None,
    };
    out.available = found.as_ref().map(|u| Offer { version: u.version.clone(), current, notes: u.body.clone(), date: u.date.map(|d| d.to_string()) });
    *pending.0.lock().unwrap() = found;
    Ok(out)
}

/// Download, verify (the plugin refuses a bad signature) and install what the last check showed,
/// then restart. Only the popover's button calls this.
pub async fn install(app: &AppHandle, pending: &Pending) -> Result<(), String> {
    let update = pending.0.lock().unwrap().take().ok_or_else(|| "no_update_pending".to_string())?;
    update.download_and_install(|_, _| {}, || {}).await.map_err(|e| e.to_string())?;
    app.restart()
}

/// Look once at start and every six hours, from the box `source` names. A found update is announced
/// to the popover and the tray tooltip; it is never installed here.
pub fn spawn_checker(app: AppHandle, source: fn(&AppHandle) -> Option<Source>) {
    tauri::async_runtime::spawn(async move {
        loop {
            let pending = app.state::<Pending>();
            if let Ok(c) = check(&app, &pending, source(&app)).await {
                if c.available.is_some() {
                    use tauri::Emitter;
                    let _ = app.emit("update", &c);
                }
            }
            tokio::time::sleep(std::time::Duration::from_secs(6 * 3600)).await;
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn channel_follows_the_version() {
        assert_eq!(channel_for("0.1.0"), Channel::Stable);
        assert_eq!(channel_for("1.4.2"), Channel::Stable);
        assert_eq!(channel_for("0.2.0-dev"), Channel::Dev);
        assert_eq!(channel_for("0.2.0-dev.7"), Channel::Dev);
        assert_eq!(channel_for("0.2.0-dev.7+abc"), Channel::Dev);
        assert_eq!(channel_for("0.2.0-rc.1"), Channel::Stable);
        assert_eq!(channel_for("0.2.0-devious"), Channel::Stable);
        assert_eq!(channel_for("0.2.0+dev"), Channel::Stable);
        assert_eq!(channel_for(""), Channel::Stable);
    }

    #[test]
    fn endpoints_are_the_box_https_and_distinct() {
        let stable = endpoint_for("https://onemind.local:8443", Channel::Stable).unwrap();
        let dev = endpoint_for("https://onemind.local:8443/", Channel::Dev).unwrap();
        assert_eq!(stable, "https://onemind.local:8443/v1/desktop/update/stable/{{target}}");
        assert_eq!(dev, "https://onemind.local:8443/v1/desktop/update/dev/{{target}}");
        assert_ne!(stable, dev);
        assert!(endpoint_ok(&stable) && endpoint_ok(&dev));
        assert_eq!(endpoint_for("http://onemind.local:8080", Channel::Stable), None, "never plain HTTP");
        assert!(!stable.contains("github"), "updates come from the box, not an outside host");
        assert!(!endpoint_ok("http://example.com/latest.json"));
        assert!(!endpoint_ok("file:///tmp/latest.json"));
        assert!(!endpoint_ok("https://"));
        assert!(!endpoint_ok("not a url"));
        assert!(!endpoint_ok(&format!("https://u:p{}example.com/latest.json", '@')));
    }

    #[test]
    fn downloads_are_moved_onto_the_box_address_in_use() {
        let u = |s: &str| url::Url::parse(s).unwrap();
        let base = "https://hub.onemind.internal:8443";
        assert_eq!(
            on_box(&u("https://onemind.local:8443/v1/desktop/update/files/stable/OneMind_0.2.0_aarch64.app.tar.gz"), base).map(|x| x.to_string()),
            Some("https://hub.onemind.internal:8443/v1/desktop/update/files/stable/OneMind_0.2.0_aarch64.app.tar.gz".into())
        );
        for bad in [
            "https://github.com/x/releases/download/OneMind.app.tar.gz",
            "https://onemind.local/v1/desktop/update/files/stable/",
            "https://onemind.local/v1/desktop/update/files/stable/a/b",
            "https://onemind.local/v1/desktop/update/files/stable/x?y=1",
            "https://onemind.local/v1/other/files/stable/x",
        ] {
            assert_eq!(on_box(&u(bad), base), None, "{bad}");
        }
        assert_eq!(on_box(&u("https://b/v1/desktop/update/files/stable/x"), "http://box"), None);
    }

    #[test]
    fn placeholder_key_keeps_updates_off() {
        assert!(!key_configured(None));
        assert!(!key_configured(Some("")));
        assert!(!key_configured(Some("  ")));
        assert!(!key_configured(Some(PLACEHOLDER_PUBKEY)));
        assert!(key_configured(Some("dW50cnVzdGVkIGNvbW1lbnQ6IG1pbmlzaWduIHB1YmxpYyBrZXk6IEFCQ0Q=")));
    }
}
