// SPDX-License-Identifier: Apache-2.0
//! The popover's top-bar controls (Lane H, H5a): the hub's desktop mode, the scoped software Stop,
//! and search. Same words and same requests as the hub and the phone (C9, C10, `/v1/search`).
//!
//! Safety rules kept here:
//! - Stop only tightens. It never needs a passkey (matching Deny), but it always goes through a
//!   confirm sheet in the popover. Resuming a Stop needs the owner's passkey on the box, so the
//!   popover sends the person to the hub for that and never resumes anything itself.
//! - A mode change is the owner's. Omni needs a passkey step-up, so it is not offered here.
//! - Search results are links the box wrote. The popover opens them only through `hub::link_path`,
//!   which accepts nothing but `onemind://app/<id>/<route>`.

use serde::Serialize;
use serde_json::{json, Value};

use crate::api::{clip, items, s, safe_id};

pub const MODE_PATH: &str = "/v1/instance/mode";
pub const STOP_PATH: &str = "/v1/stop";
pub const SEARCH_PATH: &str = "/v1/search";

/// Modes the popover lets an owner choose. Omni (thirty minutes, passkey step-up) is hub-only.
pub const SETTABLE_MODES: [&str; 5] = ["calm", "focus", "away", "night", "ops"];
const ALL_MODES: [&str; 6] = ["calm", "focus", "away", "night", "ops", "omni"];

/// The mode name of a `GET /v1/instance/mode` body, only if it is one the hub defines.
pub fn parse_mode(v: &Value) -> Option<String> {
    s(v, "mode").filter(|m| ALL_MODES.contains(&m.as_str()))
}

pub fn mode_settable(m: &str) -> bool {
    SETTABLE_MODES.contains(&m)
}

/// The Stop request body for `POST /v1/stop` (routers/stop.py). Scopes the popover offers are the
/// whole box or one category; the level is always `pause` (the hub offers freeze and safe state).
pub fn stop_body(scope: &str, duration: &str) -> Result<Value, &'static str> {
    const CATEGORIES: [&str; 8] = ["agents", "actions", "apps", "machines", "sessions", "tokens", "network", "physical"];
    if !matches!(duration, "15m" | "1h" | "until_resumed") {
        return Err("invalid_stop");
    }
    let scope = match scope {
        "everything" => json!({ "kind": "everything" }),
        c if CATEGORIES.contains(&c) => json!({ "kind": "category", "id": c }),
        _ => return Err("invalid_stop"),
    };
    Ok(json!({ "scope": scope, "level": "pause", "duration": duration }))
}

/// A fresh `Idempotency-Key` for one Stop click: a retry of the same click may reuse it, a new
/// click may not.
pub fn idempotency_key(nonce: u64) -> String {
    format!("desktop-stop-{nonce:x}-{:x}", std::process::id())
}

/// One search hit, reduced to what the popover shows.
#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Hit {
    pub title: String,
    pub subtitle: Option<String>,
    pub app_id: String,
    pub link: String,
}

pub fn search_path(q: &str) -> Option<String> {
    let q = q.trim();
    if q.is_empty() || q.chars().count() > 200 || q.chars().any(char::is_control) {
        return None;
    }
    let enc: String = url::form_urlencoded::byte_serialize(q.as_bytes()).collect();
    Some(format!("{SEARCH_PATH}?q={enc}&limit=8"))
}

/// Hits with a plain app id, a title and a link of the app deep-link form; anything else is dropped.
pub fn parse_hits(v: &Value) -> Vec<Hit> {
    items(v)
        .iter()
        .filter_map(|h| {
            let app_id = s(h, "app_id").filter(|a| safe_id(a))?;
            let link = s(h, "link").filter(|l| crate::hub::link_path(l).is_some())?;
            let title = s(h, "title").filter(|t| !t.trim().is_empty())?;
            Some(Hit { title: clip(&title, 80), subtitle: s(h, "subtitle").map(|t| clip(&t, 80)), app_id, link })
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mode_is_read_only_when_the_hub_defines_it() {
        assert_eq!(parse_mode(&json!({"mode": "focus", "observed_at": "x"})).as_deref(), Some("focus"));
        assert_eq!(parse_mode(&json!({"mode": "party"})), None);
        assert_eq!(parse_mode(&json!({})), None);
    }

    #[test]
    fn omni_is_not_settable_from_the_popover() {
        assert!(SETTABLE_MODES.iter().all(|m| mode_settable(m)));
        assert!(!mode_settable("omni") && !mode_settable("end-omni") && !mode_settable(""));
    }

    #[test]
    fn stop_body_matches_the_gateway_schema() {
        assert_eq!(stop_body("everything", "1h").unwrap(), json!({"scope": {"kind": "everything"}, "level": "pause", "duration": "1h"}));
        assert_eq!(
            stop_body("physical", "until_resumed").unwrap(),
            json!({"scope": {"kind": "category", "id": "physical"}, "level": "pause", "duration": "until_resumed"})
        );
        for (scope, dur) in [("everything", "2h"), ("kitchen", "1h"), ("", "15m"), ("everything", "")] {
            assert!(stop_body(scope, dur).is_err(), "{scope} {dur}");
        }
    }

    #[test]
    fn each_click_gets_its_own_key() {
        let (a, b) = (idempotency_key(1), idempotency_key(2));
        assert_ne!(a, b);
        assert!(a.len() <= 200 && a.chars().all(|c| c.is_ascii_alphanumeric() || c == '-'));
    }

    #[test]
    fn search_text_is_encoded_and_bounded() {
        assert_eq!(search_path(" photos of Ana ").as_deref(), Some("/v1/search?q=photos+of+Ana&limit=8"));
        assert_eq!(search_path("a&limit=100#x").as_deref(), Some("/v1/search?q=a%26limit%3D100%23x&limit=8"));
        assert_eq!(search_path("   "), None);
        assert_eq!(search_path("a\nb"), None);
        assert_eq!(search_path(&"x".repeat(201)), None);
    }

    #[test]
    fn hits_keep_only_safe_deep_links() {
        let v = json!([
            {"provider": "notes", "app_id": "notes", "type": "note", "id": "1", "title": "Trip plan", "subtitle": "Notes", "link": "onemind://app/notes/open"},
            {"app_id": "files", "title": "Evil", "link": "https://evil.example/"},
            {"app_id": "../x", "title": "Evil", "link": "onemind://app/files/open"},
            {"app_id": "files", "title": " ", "link": "onemind://app/files/open"}
        ]);
        let h = parse_hits(&v);
        assert_eq!(h.len(), 1);
        assert_eq!((h[0].title.as_str(), h[0].link.as_str()), ("Trip plan", "onemind://app/notes/open"));
    }
}
