// SPDX-License-Identifier: Apache-2.0
//! `onemind://` links (Lane H, H5b): one way to name a place in OneMind, shared with the phone and with
//! notification banners. A link is only ever a way to *look* at something: it opens a screen or a card,
//! it never approves, restarts or changes anything, and anything it does not recognise is ignored.
//!
//! | Link | Opens |
//! |---|---|
//! | `onemind://approve/<action id>` | the approval card in the popover (the plan, then Approve or Deny) |
//! | `onemind://app/<app id>/<route>` | that item in the hub window (the same form `/v1/search` returns) |
//! | `onemind://space/<1-9>` | Space 1 to 9 in the hub window |
//! | `onemind://open/<path>` | a dashboard page of the box in the hub window, e.g. `open/alerts` |
//! | `onemind://needs` | the popover, where Needs you is |
//! | `onemind-join:v2?...` | the popover's join form with the link filled in; nothing is joined until the person confirms |
//!
//! A link from Mail, Messages or a web page can reach this code, so every part is checked as plain words
//! (no scheme, host, query, `..` or percent escapes in a path) before anything is opened.

use crate::{api, hub, joinlink};

#[derive(Debug, Clone, PartialEq)]
pub enum Target {
    Approval(String),
    /// A dashboard path such as `/apps/notes/open` or `/alerts`.
    Hub(String),
    Space(u8),
    Needs,
    /// The whole join link, already checked as a desktop join link.
    Join(String),
}

pub fn parse(raw: &str) -> Option<Target> {
    let raw = raw.trim();
    if raw.len() > 4096 || raw.chars().any(char::is_control) {
        return None;
    }
    if raw.starts_with("onemind-join:") {
        return joinlink::parse(raw).ok().filter(|l| l.kind == "desktop").map(|_| Target::Join(raw.to_string()));
    }
    let rest = raw.strip_prefix("onemind://")?;
    let rest = rest.split(['?', '#']).next().unwrap_or_default();
    let (head, tail) = rest.split_once('/').unwrap_or((rest, ""));
    let tail = tail.trim_end_matches('/');
    match head {
        "approve" => api::safe_id(tail).then(|| Target::Approval(tail.to_string())),
        "app" => hub::link_path(raw).map(Target::Hub),
        "space" => tail.parse::<u8>().ok().filter(|n| (1..=9).contains(n)).map(Target::Space),
        "open" => open_path(tail).map(Target::Hub),
        "needs" if tail.is_empty() => Some(Target::Needs),
        _ => None,
    }
}

/// A box dashboard path of plain segments (`alerts`, `settings/backups`), as `/alerts`; a query or
/// fragment is dropped. `None` for an empty path or anything that is not plain words.
pub fn open_path(path: &str) -> Option<String> {
    let path = path.split(['?', '#']).next().unwrap_or_default();
    let parts: Vec<&str> = path.split('/').filter(|p| !p.is_empty()).collect();
    let ok = |p: &&str| {
        p.len() <= 64
            && p.chars().next().is_some_and(|c| c.is_ascii_alphanumeric())
            && p.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'))
            && !p.contains("..")
    };
    (!parts.is_empty() && parts.len() <= 8 && parts.iter().all(ok)).then(|| format!("/{}", parts.join("/")))
}

/// The link a banner opens when clicked, from what the box said about the item.
pub fn for_approval(action_id: &str) -> String {
    if api::safe_id(action_id) { format!("onemind://approve/{action_id}") } else { NEEDS.to_string() }
}

/// A box page link (`/alerts`, `/backups`) as a link; without a usable path, Needs you.
pub fn for_page(path: Option<&str>) -> String {
    path.and_then(open_path).map(|p| format!("onemind://open{p}")).unwrap_or_else(|| NEEDS.to_string())
}

pub const NEEDS: &str = "onemind://needs";

#[cfg(test)]
mod tests {
    use super::*;

    const JOIN: &str = "onemind-join:v2?hub=https%3A%2F%2Fbox1.local%3A8443&mdns=box1.local&ca=aabbccddeeff00112233445566778899aabbccddeeff00112233445566778899&code=7KQ4-M2XP-9D3F&kind=desktop";

    #[test]
    fn each_form_opens_its_place() {
        assert_eq!(parse("onemind://approve/6f1c9e0a-1b2c"), Some(Target::Approval("6f1c9e0a-1b2c".into())));
        assert_eq!(parse("onemind://approve/abc/"), Some(Target::Approval("abc".into())));
        assert_eq!(parse("onemind://app/notes/open"), Some(Target::Hub("/apps/notes/open".into())));
        assert_eq!(parse("onemind://space/3"), Some(Target::Space(3)));
        assert_eq!(parse("onemind://open/alerts"), Some(Target::Hub("/alerts".into())));
        assert_eq!(parse("onemind://open/settings/backups?x=1#y"), Some(Target::Hub("/settings/backups".into())));
        assert_eq!(parse("onemind://needs"), Some(Target::Needs));
        assert_eq!(parse(&format!(" {JOIN} ")), Some(Target::Join(JOIN.into())));
    }

    #[test]
    fn anything_odd_is_ignored() {
        for bad in [
            "",
            "onemind://",
            "onemind://approve",
            "onemind://approve/",
            "onemind://approve/../v1/tokens",
            "onemind://approve/a%2Fb",
            "onemind://approve/a b",
            "onemind://space/0",
            "onemind://space/10",
            "onemind://space/x",
            "onemind://open",
            "onemind://open/..",
            "onemind://open/a/%2e%2e",
            "onemind://open/@evil",
            "onemind://needs/extra",
            "onemind://delete/everything",
            "https://example.com/",
            "onemind:approve/abc",
            "onemind://app/Bad/open",
            "onemind://approve/a\nb",
        ] {
            assert_eq!(parse(bad), None, "{bad:?}");
        }
        assert_eq!(parse(&format!("onemind://open/{}", "a".repeat(5000))), None);
        // A dotted word is only a path segment on the box's own dashboard, never a host.
        assert_eq!(parse("onemind://open//evil.example/x"), Some(Target::Hub("/evil.example/x".into())));
    }

    #[test]
    fn a_join_link_must_be_a_desktop_one() {
        assert_eq!(parse(&JOIN.replace("kind=desktop", "kind=phone")), None);
        assert_eq!(parse("onemind-join:v2?hub=nonsense"), None);
        assert_eq!(parse("onemind-join:v1?x=1"), None);
    }

    #[test]
    fn banner_links_come_back_through_parse() {
        assert_eq!(parse(&for_approval("act-1")), Some(Target::Approval("act-1".into())));
        assert_eq!(parse(&for_page(Some("/alerts"))), Some(Target::Hub("/alerts".into())));
        assert_eq!(parse(&for_page(Some("/approvals/e104c3e9"))), Some(Target::Hub("/approvals/e104c3e9".into())));
        assert_eq!(parse(&for_page(Some("/backups?run=1"))), Some(Target::Hub("/backups".into())));
        // A page the box named badly falls back to Needs you rather than opening something odd.
        for odd in [None, Some(""), Some("/"), Some("https://evil.example/"), Some("/a/../b")] {
            assert_eq!(for_page(odd), NEEDS, "{odd:?}");
        }
        assert_eq!(for_approval("a/b"), NEEDS);
    }
}
