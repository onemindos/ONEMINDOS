// SPDX-License-Identifier: Apache-2.0
//! The system-wide key that opens OneMind from any app (Lane H, H2d; founder decision 2026-12-02:
//! Control+Space, changeable). This file holds the rules and the saved choice; lib.rs registers the key
//! with the OS (`tauri-plugin-global-shortcut`, Apache-2.0 OR MIT).
//!
//! Rules, so a typo cannot take over the keyboard:
//! - at least one modifier other than Shift (a bare letter or Shift+letter would steal typing);
//! - the key is a letter, a digit, Space or F1 to F12;
//! - a few combinations the system owns (Cmd+Q, Cmd+Tab, Cmd+Space, Alt+F4) are refused.
//!
//! Control+Space is also macOS's default "previous input source" key, which most people switch off.
//! If the OS already holds the key, registering fails and the app says so; it never takes it silently.

use serde::{Deserialize, Serialize};
use std::path::PathBuf;

pub const DEFAULT: &str = "Control+Space";

/// Modifier names in the order the saved text uses.
const MODS: [&str; 4] = ["Control", "Alt", "Shift", "Super"];

/// The saved, canonical form of a key combination typed as `Ctrl+Space`, `cmd+alt+k`, `Option+Space`
/// and so on; `None` when it breaks a rule above.
pub fn normalize(input: &str) -> Option<String> {
    let mut mods = [false; 4];
    let mut key: Option<String> = None;
    for part in input.split('+').map(str::trim) {
        let m = match part.to_ascii_lowercase().as_str() {
            "control" | "ctrl" => Some(0),
            "alt" | "option" | "opt" => Some(1),
            "shift" => Some(2),
            "super" | "cmd" | "command" | "meta" | "win" => Some(3),
            _ => None,
        };
        match m {
            Some(i) => mods[i] = true,
            None if key.is_none() => key = Some(canonical_key(part)?),
            None => return None,
        }
    }
    let key = key?;
    if !(mods[0] || mods[1] || mods[3]) {
        return None;
    }
    let combo: Vec<&str> = MODS.iter().enumerate().filter(|(i, _)| mods[*i]).map(|(_, m)| *m).collect();
    let out = format!("{}+{key}", combo.join("+"));
    (!reserved(&out)).then_some(out)
}

fn canonical_key(k: &str) -> Option<String> {
    let up = k.to_ascii_uppercase();
    let ok = (up.len() == 1 && up.chars().all(|c| c.is_ascii_uppercase() || c.is_ascii_digit()))
        || up == "SPACE"
        || up.strip_prefix('F').and_then(|n| n.parse::<u8>().ok()).is_some_and(|n| (1..=12).contains(&n));
    ok.then(|| if up == "SPACE" { "Space".to_string() } else { up })
}

fn reserved(canonical: &str) -> bool {
    matches!(canonical, "Super+Q" | "Super+Tab" | "Super+Space" | "Alt+F4" | "Super+W" | "Super+H" | "Super+M")
}

/// Saved choices that belong to this computer, not to a box.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Prefs {
    /// The global key, or empty for off.
    #[serde(default = "default_key")]
    pub global_key: String,
}

fn default_key() -> String {
    DEFAULT.to_string()
}

impl Default for Prefs {
    fn default() -> Self {
        Prefs { global_key: default_key() }
    }
}

impl Prefs {
    /// A missing or unreadable file, or a saved key that no longer passes the rules, gives the default.
    pub fn load(dir: &std::path::Path) -> Prefs {
        let mut p: Prefs = std::fs::read(dir.join("prefs.json")).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
        if !p.global_key.is_empty() {
            p.global_key = normalize(&p.global_key).unwrap_or_else(default_key);
        }
        p
    }

    pub fn save(&self, dir: PathBuf) -> Result<(), String> {
        std::fs::create_dir_all(&dir).map_err(|_| "config_write_failed".to_string())?;
        let path = dir.join("prefs.json");
        let tmp = path.with_extension("json.tmp");
        std::fs::write(&tmp, serde_json::to_vec_pretty(self).map_err(|_| "config_write_failed".to_string())?).map_err(|_| "config_write_failed".to_string())?;
        std::fs::rename(&tmp, &path).map_err(|_| "config_write_failed".to_string())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn spellings_become_one_canonical_form() {
        for (typed, want) in [
            ("Control+Space", "Control+Space"),
            ("ctrl+space", "Control+Space"),
            ("Space+Ctrl", "Control+Space"),
            ("option+Space", "Alt+Space"),
            ("Cmd+Alt+k", "Alt+Super+K"),
            ("Shift+Ctrl+9", "Control+Shift+9"),
            ("control + F12", "Control+F12"),
        ] {
            assert_eq!(normalize(typed).as_deref(), Some(want), "{typed}");
        }
    }

    #[test]
    fn a_key_that_would_steal_typing_or_the_system_is_refused() {
        for bad in ["", "Space", "K", "Shift+K", "Shift+Space", "Control", "Control+", "Control+Alt", "Control+Enter", "Control+F13", "Control+F0", "Control+Space+K", "Control+é", "Super+Q", "Cmd+Tab", "Cmd+Space", "Alt+F4"] {
            assert_eq!(normalize(bad), None, "{bad:?}");
        }
    }

    #[test]
    fn the_default_is_valid_and_canonical() {
        assert_eq!(normalize(DEFAULT).as_deref(), Some(DEFAULT));
    }

    #[test]
    fn prefs_survive_a_round_trip_and_repair_themselves() {
        let dir = std::env::temp_dir().join(format!("onemind-prefs-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        assert_eq!(Prefs::load(&dir), Prefs::default(), "no file: the default");
        Prefs { global_key: "Alt+Space".into() }.save(dir.clone()).unwrap();
        assert_eq!(Prefs::load(&dir).global_key, "Alt+Space");
        Prefs { global_key: String::new() }.save(dir.clone()).unwrap();
        assert_eq!(Prefs::load(&dir).global_key, "", "off stays off");
        std::fs::write(dir.join("prefs.json"), br#"{"global_key":"Shift+K"}"#).unwrap();
        assert_eq!(Prefs::load(&dir).global_key, DEFAULT, "a key that breaks the rules is replaced");
        std::fs::write(dir.join("prefs.json"), b"not json").unwrap();
        assert_eq!(Prefs::load(&dir), Prefs::default());
        let _ = std::fs::remove_dir_all(&dir);
    }
}
