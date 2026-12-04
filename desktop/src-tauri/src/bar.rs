// SPDX-License-Identifier: Apache-2.0
//! The floating OneMind bar (Lane H, H1; research/ONEMIND-EXPERIENCE.md §3.1): the global key opens a small
//! always-on-top window from any app, with what the box really reports and nothing else:
//! the brief line, the field, what needs you, what AI is doing, and Pick up and moments when the box has
//! them. Enter hands what was typed to the hub window's run bar; the bar never approves or stops anything.
//!
//! This file holds the rules (what each row says, which signals make the disc, the scripts handed to the
//! hub window) as plain functions with tests. lib.rs registers the key, fetches and shows the window.
//!
//! Windows: the same code runs there. The key is Control+Space (an input-method switch on some Windows
//! setups; the key is changeable in the popover), the window skips the taskbar, and the tray icon is the
//! disc drawn by disc.rs.

use crate::api::{Agents, Status};
use crate::disc::{self, Disc, Signals};
use serde::Serialize;
use serde_json::Value;

pub const LABEL: &str = "bar";

/// Decisions and serious alerts that wait for the person on one box (the same count the disc uses).
pub fn needs(st: &Status) -> usize {
    st.pending.len() + st.alerts.as_ref().map_or(0, |a| a.iter().filter(|x| x.state == "open" && x.severity != "info").count())
}

/// The disc state for everything this computer knows: a stop on any box wins, then no box answering.
pub fn signals(all: &[&Status], listening: bool) -> Signals {
    Signals {
        stopped: all.iter().any(|s| s.reachable && s.stopped == Some(true)),
        reachable: all.iter().any(|s| s.reachable),
        listening,
        answering: false,
        waiting: all.iter().any(|s| s.reachable && needs(s) > 0),
        // The box does not report these yet (task X1); they stay off rather than be guessed.
        working: false,
        moving: false,
    }
}

/// Total waiting across boxes that answer.
pub fn needs_all(all: &[&Status]) -> usize {
    all.iter().filter(|s| s.reachable).map(|s| needs(s)).sum()
}

pub fn disc_for(all: &[&Status]) -> Disc {
    disc::pick(&signals(all, false))
}

/// The tooltip of the menu-bar disc: the state word, then what is true.
pub fn tooltip(state: Disc, needs: usize, boxes_down: usize) -> String {
    let mut parts = vec![state.word().to_string()];
    if needs > 0 {
        parts.push(format!("{needs} waiting for you"));
    }
    if boxes_down > 0 && state != Disc::Unreachable {
        parts.push(format!("{boxes_down} box(es) not reachable"));
    }
    format!("OneMind: {}", parts.join(", "))
}

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Row {
    pub text: String,
    /// False: nothing to act on, drawn quietly.
    pub active: bool,
}

pub fn needs_row(count: usize) -> Row {
    if count == 0 {
        Row { text: "Nothing needs you".into(), active: false }
    } else if count == 1 {
        Row { text: "1 decision is waiting for you".into(), active: true }
    } else {
        Row { text: format!("{count} decisions are waiting for you"), active: true }
    }
}

/// What AI is doing. `None` when the box has no agents or does not say: the row is not drawn.
pub fn ai_row(agents: Option<&Agents>, stopped: bool) -> Option<Row> {
    if stopped {
        return Some(Row { text: "AI is stopped. Every agent is refused until you resume.".into(), active: true });
    }
    let a = agents.filter(|a| a.total > 0)?;
    let plural = |n: usize| if n == 1 { "agent" } else { "agents" };
    Some(if a.active_24h > 0 {
        let mut t = format!("{} {} active in the last 24 hours", a.active_24h, plural(a.active_24h));
        if a.waiting > 0 {
            t.push_str(&format!(", {} waiting for your decision", a.waiting));
        }
        Row { text: t, active: true }
    } else {
        Row { text: "No AI activity in the last 24 hours".into(), active: false }
    })
}

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Brief {
    pub text: String,
    /// Unix seconds when the box answered; the window shows its age.
    pub read_at: u64,
}

#[derive(Debug, Clone, Serialize)]
pub struct BarView {
    pub disc: Disc,
    pub word: &'static str,
    pub reader: &'static str,
    pub box_name: Option<String>,
    pub brief: Option<Brief>,
    /// Why there is no brief line, in plain words (no box, box not reachable, the box says no).
    pub brief_note: Option<String>,
    pub needs: Row,
    pub ai: Option<Row>,
    /// Pick up (another of your devices) and moments: the box has no store for them yet (tasks X6, X3a), so
    /// these stay empty and the window draws nothing for them.
    pub pickup: Option<Row>,
    pub moments: Vec<Row>,
    /// The global key, so the footer can show it.
    pub key: String,
}

/// An IANA zone name is letters, digits and `/ _ - +`; anything else is not put into a URL.
pub fn safe_zone(z: &str) -> Option<&str> {
    let ok = !z.is_empty() && z.len() <= 64 && z.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '/' | '_' | '-' | '+'));
    ok.then_some(z)
}

pub fn briefing_path(zone: &str) -> String {
    format!("/v1/legacy/briefing?timezone={}", safe_zone(zone).unwrap_or("UTC").replace('+', "%2B").replace('/', "%2F"))
}

/// The brief text from `GET /v1/legacy/briefing` (`{text}`); empty or missing is "no brief".
pub fn parse_brief(v: &Value, read_at: u64) -> Option<Brief> {
    let text = v.get("text").and_then(Value::as_str)?.trim();
    (!text.is_empty()).then(|| Brief { text: crate::api::clip(text, 300), read_at })
}

// ---- what the bar hands to the hub window ----

/// Longest sentence the bar passes on.
pub const QUERY_MAX: usize = 500;

/// Puts `query` in the hub window's run bar and focuses it, through the input's native setter so the page's
/// own input handler sees it. The text is a JSON string literal, so it cannot leave the string.
pub fn submit_script(query: &str) -> String {
    let q: String = query.chars().filter(|c| !c.is_control()).take(QUERY_MAX).collect();
    let lit = serde_json::to_string(q.trim()).unwrap_or_else(|_| "\"\"".into());
    format!(
        "(function(){{var i=document.getElementById('dsk-runbar-input');if(!i)return;i.focus();var q={lit};if(!q)return;\
         Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(i,q);\
         i.dispatchEvent(new Event('input',{{bubbles:true}}));}})()"
    )
}

/// The places the bar's rows may open in the hub window. Anything else is refused.
pub fn go_path(dest: &str) -> Option<&'static str> {
    match dest {
        "needs" => Some("/approvals"),
        "overview" => Some("/overview"),
        "legacy" => Some("/legacy"),
        _ => None,
    }
}

pub fn go_script(dest: &str) -> Option<String> {
    go_path(dest).map(|p| format!("if(location.pathname!=='{p}')location.assign('{p}')"))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::api::{Alert, Pending};
    use serde_json::json;

    fn st(reachable: bool) -> Status {
        Status { reachable, ..Status::unasked("b1") }
    }

    fn pending() -> Pending {
        Pending { id: "a1".into(), kind: "app.install".into(), target: None, requested_by: None, expires_at: None, risk: None }
    }

    fn alert(sev: &str, state: &str) -> Alert {
        Alert { id: "al1".into(), severity: sev.into(), title: "t".into(), state: state.into(), link: None }
    }

    #[test]
    fn needs_counts_decisions_and_serious_open_alerts_only() {
        let mut s = st(true);
        assert_eq!(needs(&s), 0);
        s.pending = vec![pending()];
        s.alerts = Some(vec![alert("info", "open"), alert("warning", "open"), alert("critical", "acknowledged")]);
        assert_eq!(needs(&s), 2);
    }

    #[test]
    fn the_disc_follows_what_the_boxes_report() {
        assert_eq!(disc_for(&[]), Disc::Unreachable);
        assert_eq!(disc_for(&[&st(false)]), Disc::Unreachable);
        assert_eq!(disc_for(&[&st(true)]), Disc::Calm);
        let mut waiting = st(true);
        waiting.pending = vec![pending()];
        assert_eq!(disc_for(&[&waiting]), Disc::Waiting);
        let mut stopped = st(true);
        stopped.stopped = Some(true);
        stopped.pending = vec![pending()];
        assert_eq!(disc_for(&[&stopped, &waiting]), Disc::Stopped, "a stop beats everything");
        // One box down does not hide the other one's state.
        assert_eq!(disc_for(&[&st(false), &waiting]), Disc::Waiting);
    }

    #[test]
    fn a_box_that_does_not_answer_cannot_stop_or_wait() {
        let mut s = st(false);
        s.stopped = Some(true);
        s.pending = vec![pending()];
        assert_eq!(disc_for(&[&s]), Disc::Unreachable);
    }

    #[test]
    fn working_and_moving_in_are_never_guessed() {
        let mut s = st(true);
        s.agents = Some(Agents { total: 3, active_24h: 3, waiting: 0 });
        assert_eq!(disc_for(&[&s]), Disc::Calm);
    }

    #[test]
    fn rows_say_only_what_is_true() {
        assert_eq!(needs_row(0), Row { text: "Nothing needs you".into(), active: false });
        assert_eq!(needs_row(1).text, "1 decision is waiting for you");
        assert_eq!(needs_row(4).text, "4 decisions are waiting for you");
        assert_eq!(ai_row(None, false), None, "not drawn when the box does not say");
        assert_eq!(ai_row(Some(&Agents { total: 0, active_24h: 0, waiting: 0 }), false), None, "not drawn with no agents");
        assert_eq!(ai_row(Some(&Agents { total: 2, active_24h: 0, waiting: 0 }), false).unwrap().text, "No AI activity in the last 24 hours");
        assert_eq!(
            ai_row(Some(&Agents { total: 2, active_24h: 1, waiting: 2 }), false).unwrap().text,
            "1 agent active in the last 24 hours, 2 waiting for your decision"
        );
        assert!(ai_row(None, true).unwrap().text.starts_with("AI is stopped"));
    }

    #[test]
    fn the_tooltip_has_words_and_no_number_for_the_disc_itself() {
        assert_eq!(tooltip(Disc::Calm, 0, 0), "OneMind: Calm");
        assert_eq!(tooltip(Disc::Waiting, 2, 1), "OneMind: Waiting, 2 waiting for you, 1 box(es) not reachable");
        assert_eq!(tooltip(Disc::Unreachable, 0, 1), "OneMind: Offline");
    }

    #[test]
    fn the_brief_is_the_boxs_text_or_nothing() {
        assert_eq!(parse_brief(&json!({"text": " Good morning, Zeus. 1 alert · 0 approvals. "}), 7).unwrap().text, "Good morning, Zeus. 1 alert · 0 approvals.");
        assert_eq!(parse_brief(&json!({"text": "  "}), 7), None);
        assert_eq!(parse_brief(&json!({}), 7), None);
        assert_eq!(parse_brief(&json!({"text": "x".repeat(900)}), 7).unwrap().text.chars().count(), 300);
    }

    #[test]
    fn the_time_zone_is_checked_before_it_goes_into_a_url() {
        assert_eq!(briefing_path("America/New_York"), "/v1/legacy/briefing?timezone=America%2FNew_York");
        assert_eq!(briefing_path("Etc/GMT+5"), "/v1/legacy/briefing?timezone=Etc%2FGMT%2B5");
        for bad in ["", "a b", "x&y=1", "../../v1/tokens?", &"z".repeat(65)] {
            assert_eq!(briefing_path(bad), "/v1/legacy/briefing?timezone=UTC", "{bad}");
        }
    }

    #[test]
    fn typed_text_cannot_leave_the_script_string() {
        let s = submit_script("hello\"); alert(1); (\"");
        assert!(s.contains(r#"var q="hello\"); alert(1); (\"";"#), "{s}");
        let s = submit_script("two\nlines\u{7}");
        assert!(s.contains(r#"var q="twolines";"#), "{s}");
        assert!(submit_script(&"a".repeat(2000)).len() < 1000);
        assert!(submit_script("   ").contains(r#"var q="";"#));
    }

    #[test]
    fn the_bar_opens_only_known_places_in_the_hub() {
        assert_eq!(go_path("needs"), Some("/approvals"));
        assert_eq!(go_path("https://evil.example"), None);
        assert_eq!(go_path("../x"), None);
        assert!(go_script("legacy").unwrap().contains("'/legacy'"));
        assert_eq!(go_script("nope"), None);
    }
}
