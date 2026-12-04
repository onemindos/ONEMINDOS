// SPDX-License-Identifier: Apache-2.0
//! Joining this computer to the box's own mesh (founder, 2026-12-02: Headscale only, no Tailscale
//! account). The box runs Headscale; this computer runs the official open-source Tailscale client
//! pointed at it. Four steps, each one the box or the person controls:
//!
//! 1. **Trust the box.** The Tailscale client speaks TLS to the box's Headscale, whose certificate
//!    comes from the box's own CA, so the computer must trust that CA. The app downloads the box's
//!    trust profile over the pinned connection (so it is the real box's) and opens it; the person
//!    installs it in System Settings. Nothing is installed silently.
//! 2. **Ask.** `POST /v1/mesh/devices` files `mesh.device.add` (contract §12.22). An owner approves it
//!    on the box, the phone or this app's Needs you list, with the box's own step-up.
//! 3. **Collect once.** `POST /v1/mesh/devices/key` hands the approved key to the person who asked,
//!    once; the box keeps no copy. The app collects it only after it found the Tailscale client, so a
//!    key is never fetched that nothing can use.
//! 4. **Sign in.** The app runs that client's own CLI with fixed arguments (no shell): `login`
//!    adds a separate profile, so an existing one is left alone. The key goes through a file only
//!    this user can read (`--auth-key=file:`), never on the command line where `ps` would show it,
//!    and the file is deleted as soon as the client returns. The key is single use and lives ten
//!    minutes on the box's side either way.
//!
//! The client is looked up only at the fixed places its installers use, never on `PATH`.

use serde::Serialize;
use serde_json::Value;
use std::path::{Path, PathBuf};
use std::time::Duration;

use crate::api;

pub const DEVICES_PATH: &str = "/v1/mesh/devices";
pub const KEY_PATH: &str = "/v1/mesh/devices/key";
pub const TRUST_PROFILE_PATH: &str = "/v1/tls/onemind.mobileconfig";
const CLIENT_TIMEOUT: Duration = Duration::from_secs(60);

/// Where each platform's official installer puts the Tailscale CLI.
pub fn client_candidates(os: &str) -> &'static [&'static str] {
    match os {
        "macos" => &[
            "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
            "/usr/local/bin/tailscale",
            "/opt/homebrew/bin/tailscale",
        ],
        "linux" => &["/usr/bin/tailscale", "/usr/sbin/tailscale"],
        "windows" => &["C:\\Program Files\\Tailscale\\tailscale.exe"],
        _ => &[],
    }
}

pub fn find_client() -> Option<PathBuf> {
    client_candidates(std::env::consts::OS).iter().map(PathBuf::from).find(|p| p.is_file())
}

/// What the popover shows about the mesh for one box.
#[derive(Debug, Clone, Serialize, PartialEq, Default)]
pub struct MeshInfo {
    /// The box's mesh: `on` or `off`; `unknown` when the box did not say.
    pub mesh: String,
    /// Headscale on the box: `up`, `down` or `off`.
    pub control: String,
    /// The official Tailscale client is installed on this computer.
    pub client_found: bool,
    /// This build carries the built-in mesh client (meshd.rs), so no Tailscale app is needed.
    pub builtin: bool,
    /// This person's devices on the mesh (labels and whether each is online).
    pub devices: Vec<Device>,
    /// Approved keys waiting for this person to collect them.
    pub ready: Vec<Ready>,
}

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Device {
    pub label: String,
    pub online: bool,
}

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Ready {
    pub action_id: String,
    pub label: String,
    pub expires_at: String,
}

pub fn parse_devices(v: &Value, client_found: bool) -> MeshInfo {
    let str_of = |x: &Value, k: &str| x.get(k).and_then(Value::as_str).unwrap_or_default().to_string();
    let list = |k: &str| v.get(k).and_then(Value::as_array).cloned().unwrap_or_default();
    MeshInfo {
        mesh: v.get("mesh").and_then(Value::as_str).unwrap_or("unknown").to_string(),
        control: v.get("control").and_then(Value::as_str).unwrap_or("off").to_string(),
        client_found,
        builtin: false,
        devices: list("devices")
            .iter()
            .filter(|d| d.get("mine").and_then(Value::as_bool) == Some(true))
            .map(|d| Device { label: api::clip(&str_of(d, "label"), 40), online: d.get("online").and_then(Value::as_bool) == Some(true) })
            .collect(),
        ready: list("pending_keys")
            .iter()
            .filter(|k| api::safe_id(&str_of(k, "action_id")))
            .map(|k| Ready { action_id: str_of(k, "action_id"), label: api::clip(&str_of(k, "label"), 40), expires_at: str_of(k, "expires_at") })
            .collect(),
    }
}

/// The box's own device label rule (core/onemind_core/mesh_devices.py LABEL_PATTERN): a word
/// character first, then letters, digits, spaces and `.'()-`, at most 40 in all.
pub fn label_ok(l: &str) -> bool {
    let mut c = l.chars();
    let first_ok = c.next().is_some_and(|f| f.is_alphanumeric() || f == '_');
    first_ok && l.chars().count() <= 40 && c.all(|x| x.is_alphanumeric() || " _.'()-".contains(x))
}

/// The coordinator address the key came with: `https://host[:port]` and nothing else. The CLI gets
/// it as one argument; anything that is not a plain HTTPS address is refused before it runs.
pub fn control_ok(url: &str) -> bool {
    crate::joinlink::https_base(url).is_some_and(|u| u == url.trim_end_matches('/'))
}

/// The one-time key Headscale minted: letters, digits and dashes only (it goes into a file, but a
/// key with anything else in it is not one the box made).
pub fn key_ok(k: &str) -> bool {
    !k.is_empty() && k.len() <= 200 && k.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-' || c == b'_')
}

/// The client's arguments. `login` (not `up`) adds a profile next to any the person already has.
pub fn login_args(control_url: &str, key_file: &Path) -> Vec<String> {
    vec!["login".into(), format!("--login-server={control_url}"), format!("--auth-key=file:{}", key_file.display())]
}

/// The client's error in plain words, for the most common reasons; else the error code.
pub fn client_error(stderr: &str) -> &'static str {
    let e = stderr.to_ascii_lowercase();
    if e.contains("x509") || e.contains("certificate") {
        "mesh_untrusted_ca"
    } else if e.contains("no such host") || e.contains("lookup") {
        "mesh_control_unresolved"
    } else if e.contains("invalid key") || e.contains("authkey") || e.contains("auth key") || e.contains("expired") {
        "mesh_key_refused"
    } else if e.contains("permission") || e.contains("access denied") || e.contains("not running") || e.contains("failed to connect to local tailscale") {
        "mesh_client_not_running"
    } else {
        "mesh_client_failed"
    }
}

/// Write the key to a file only this user can read, run the client, then delete the file.
pub async fn sign_in(client: &Path, dir: &Path, control_url: &str, key: &str) -> Result<(), String> {
    if !control_ok(control_url) {
        return Err("mesh_control_refused".into());
    }
    if !key_ok(key) {
        return Err("mesh_key_refused".into());
    }
    std::fs::create_dir_all(dir).map_err(|_| "mesh_key_file".to_string())?;
    let file = dir.join(format!("mesh-key-{}", std::process::id()));
    write_private(&file, key).map_err(|_| "mesh_key_file".to_string())?;
    let run = tokio::process::Command::new(client).args(login_args(control_url, &file)).kill_on_drop(true).output();
    let out = tokio::time::timeout(CLIENT_TIMEOUT, run).await;
    let _ = std::fs::remove_file(&file);
    match out {
        Err(_) => Err("mesh_client_timeout".into()),
        Ok(Err(_)) => Err("mesh_client_failed".into()),
        Ok(Ok(o)) if o.status.success() => Ok(()),
        Ok(Ok(o)) => Err(client_error(&String::from_utf8_lossy(&o.stderr)).into()),
    }
}

#[cfg(unix)]
pub(crate) fn write_private(file: &Path, key: &str) -> std::io::Result<()> {
    use std::io::Write;
    use std::os::unix::fs::OpenOptionsExt;
    let _ = std::fs::remove_file(file);
    let mut f = std::fs::OpenOptions::new().write(true).create_new(true).mode(0o600).open(file)?;
    f.write_all(key.as_bytes())
}

#[cfg(not(unix))]
pub(crate) fn write_private(file: &Path, key: &str) -> std::io::Result<()> {
    // The app's own data folder sits in the user's profile, which other users cannot read.
    let _ = std::fs::remove_file(file);
    std::fs::write(file, key)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn the_client_is_looked_up_only_at_fixed_places() {
        for os in ["macos", "linux", "windows"] {
            assert!(!client_candidates(os).is_empty());
            assert!(client_candidates(os).iter().all(|p| p.starts_with('/') || p.starts_with("C:\\")), "{os}");
        }
        assert!(client_candidates("plan9").is_empty());
    }

    #[test]
    fn devices_show_only_mine_and_ready_keys_with_safe_ids() {
        let v = json!({
            "mesh": "on", "control": "up",
            "devices": [{"id": "1", "label": "Laptop", "online": true, "mine": true},
                        {"id": "2", "label": "Someone else", "online": true, "mine": false}],
            "pending_keys": [{"action_id": "act_1", "label": "Laptop", "expires_at": "2026-12-02T12:00:00Z"},
                             {"action_id": "../bad", "label": "x", "expires_at": ""}]
        });
        let m = parse_devices(&v, true);
        assert_eq!(m.mesh, "on");
        assert_eq!(m.control, "up");
        assert!(m.client_found);
        assert_eq!(m.devices, vec![Device { label: "Laptop".into(), online: true }]);
        assert_eq!(m.ready.len(), 1);
        assert_eq!(m.ready[0].action_id, "act_1");
        let empty = parse_devices(&json!({}), false);
        assert_eq!((empty.mesh.as_str(), empty.control.as_str()), ("unknown", "off"));
    }

    #[test]
    fn labels_follow_the_box_rule() {
        assert!(label_ok("Zeus MacBook") && label_ok("Mac (work)") && label_ok("O'Neil-2"));
        assert!(!label_ok("") && !label_ok(" lead") && !label_ok("a;b") && !label_ok(&"x".repeat(41)));
    }

    #[test]
    fn only_a_plain_https_coordinator_reaches_the_command() {
        assert!(control_ok("https://control.onemind.internal:8444"));
        assert!(control_ok("https://mesh.example.org"));
        for bad in [
            "http://control.onemind.internal:8444",
            "https://control.onemind.internal:8444/path",
            "https://a.example --exit-node=x",
            "--login-server=https://evil.example",
            &format!("https://user{}evil.example", '@'),
            "",
        ] {
            assert!(!control_ok(bad), "{bad}");
        }
    }

    #[test]
    fn keys_and_arguments() {
        assert!(key_ok("hskey-auth-AbC_123-xyz"));
        assert!(!key_ok("") && !key_ok("a b") && !key_ok("a\nb") && !key_ok("$(x)"));
        let args = login_args("https://control.onemind.internal:8444", Path::new("/tmp/k"));
        assert_eq!(args, vec!["login", "--login-server=https://control.onemind.internal:8444", "--auth-key=file:/tmp/k"]);
        assert!(!args.iter().any(|a| a.contains("hskey")), "the key itself is never an argument");
    }

    #[test]
    fn client_errors_in_plain_words() {
        assert_eq!(client_error("x509: certificate signed by unknown authority"), "mesh_untrusted_ca");
        assert_eq!(client_error("dial tcp: lookup control.onemind.internal: no such host"), "mesh_control_unresolved");
        assert_eq!(client_error("backend error: invalid key"), "mesh_key_refused");
        assert_eq!(client_error("failed to connect to local Tailscale daemon"), "mesh_client_not_running");
        assert_eq!(client_error("something else"), "mesh_client_failed");
    }

    #[cfg(unix)]
    #[tokio::test]
    async fn the_key_file_is_private_and_gone_afterwards() {
        let dir = std::env::temp_dir().join(format!("onemind-meshjoin-test-{}", std::process::id()));
        // `/usr/bin/false` stands in for the client: it fails, and the file must still be removed.
        let got = sign_in(Path::new("/usr/bin/false"), &dir, "https://control.onemind.internal:8444", "hskey-test").await;
        assert_eq!(got, Err("mesh_client_failed".into()));
        assert!(std::fs::read_dir(&dir).unwrap().next().is_none(), "no key file is left behind");
        let refused = sign_in(Path::new("/usr/bin/true"), &dir, "http://evil.example", "hskey-test").await;
        assert_eq!(refused, Err("mesh_control_refused".into()));
        let f = dir.join("probe");
        write_private(&f, "k").unwrap();
        use std::os::unix::fs::PermissionsExt;
        assert_eq!(std::fs::metadata(&f).unwrap().permissions().mode() & 0o777, 0o600);
        let _ = std::fs::remove_dir_all(&dir);
    }
}
