// SPDX-License-Identifier: Apache-2.0
//! Open in Finder / Explorer / Files (files-webdav, #722; H3): how this computer opens the box's files.
//!
//! - macOS: Finder mounts the person's own Samba share (`smb://<box>/<share>`, the one Files > Network
//!   shares turned on) with `mount volume`, the same as Go > Connect to Server. The mounted share is
//!   listed under Locations in Finder's sidebar while it is mounted (Finder > Settings > Sidebar >
//!   "Connected servers" must be ticked, which is the default). Finder asks for the SMB password
//!   (Settings > Account and security on the box) and keeps it in the keychain. With no active home
//!   share it falls back to the box's WebDAV door (`https://<box>/dav/`) and an app password.
//! - Linux: the file manager opens `davs://<box>/dav/` (GNOME Files, KDE Dolphin), the same door.
//! - Windows: File Explorer opens the SMB share `\\<box>\`. Microsoft deprecated its WebDAV client
//!   (the WebClient service), so Windows stays on SMB (File sharing on the box).
//!
//! The box answers WebDAV only from the LAN and the mesh; elsewhere Finder simply finds nothing.

use serde_json::Value;
use url::{Host, Url};

/// Where the box lists the Samba shares (`shares.smb.list`).
pub const SHARES_PATH: &str = "/v1/shares/smb";

/// An SMB share name as the box writes it (smbshares.share_name): lower case letters, digits, `_` and `-`.
fn share_name_ok(n: &str) -> bool {
    (1..=40).contains(&n.len()) && n.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '_' || c == '-')
}

/// The name of this person's active home share from `GET /v1/shares/smb`. With the person's id it takes
/// their share; without it only a single active home share is taken, never a guess among several.
/// Time Machine shares are never mounted from here.
pub fn home_share(v: &Value, me: Option<&str>) -> Option<String> {
    let mut found = v
        .get("shares")?
        .as_array()?
        .iter()
        .filter(|s| s.get("kind").and_then(Value::as_str) == Some("home") && s.get("state").and_then(Value::as_str) == Some("active"))
        .filter(|s| me.is_none_or(|m| s.get("person_id").and_then(Value::as_str) == Some(m)))
        .filter_map(|s| s.get("name").and_then(Value::as_str))
        .filter(|n| share_name_ok(n));
    let first = found.next()?;
    found.next().is_none().then(|| first.to_string())
}

/// `smb://<host>/<share>` for the box at `base_url`: the same host the app paired with (its LAN or mesh
/// name), so the share is reached on the path the app already uses. `None` for an odd host or share name.
pub fn smb_url(base_url: &str, share: &str) -> Option<String> {
    if !share_name_ok(share) {
        return None;
    }
    let host = match Url::parse(base_url).ok()?.host()? {
        Host::Domain(d) if d.chars().all(|c| c.is_ascii_alphanumeric() || c == '.' || c == '-') => d.to_string(),
        Host::Ipv4(ip) => ip.to_string(),
        Host::Ipv6(ip) => format!("[{ip}]"),
        Host::Domain(_) => return None,
    };
    Some(format!("smb://{host}/{share}"))
}

#[derive(Debug, PartialEq, Eq)]
pub enum Target {
    /// macOS: the AppleScript `mount volume` of this URL.
    Mount(String),
    /// Linux: a davs:// (or dav:// for a plain-HTTP box) URL for the file manager.
    Url(String),
    /// Windows: an SMB path for File Explorer.
    Path(String),
}

/// The menu and button text for this computer.
pub fn label(os: &str) -> &'static str {
    match os {
        "macos" => "Open in Finder",
        "windows" => "Open in Explorer",
        _ => "Open in Files",
    }
}

/// What to open for a box at `base_url` (its paired address) on `os` (std::env::consts::OS).
pub fn target(os: &str, base_url: &str) -> Option<Target> {
    let u = Url::parse(base_url).ok()?;
    let host = match u.host()? {
        Host::Domain(d) if d.chars().all(|c| c.is_ascii_alphanumeric() || c == '.' || c == '-') => d.to_string(),
        Host::Domain(_) => return None,
        Host::Ipv4(ip) => ip.to_string(),
        Host::Ipv6(ip) => format!("[{ip}]"),
    };
    let tls = match u.scheme() {
        "https" => true,
        "http" => false,
        _ => return None,
    };
    let port = u.port().map(|p| format!(":{p}")).unwrap_or_default();
    Some(match os {
        "windows" => Target::Path(format!(r"\\{}\", crate::address::host_of(base_url)?)),
        "macos" => Target::Mount(format!("{}://{host}{port}/dav/", if tls { "https" } else { "http" })),
        _ => Target::Url(format!("{}://{host}{port}/dav/", if tls { "davs" } else { "dav" })),
    })
}

/// The AppleScript that mounts `url`. `target` builds the URL from a parsed host made only of letters,
/// digits, dots, dashes, colons and brackets, so it can never close the quoted string.
pub fn mount_script(url: &str) -> Option<String> {
    if url.contains(['"', '\\', '\n', '\r']) {
        return None;
    }
    Some(format!("mount volume \"{url}\""))
}

/// The tray line that says how the box is doing: name, then online or not.
pub fn state_line(name: Option<&str>, reachable: Option<bool>) -> String {
    match (name, reachable) {
        (None, _) => "No box paired yet".to_string(),
        (Some(n), None) => format!("{n}: checking…"),
        (Some(n), Some(true)) => format!("{n}: online"),
        (Some(n), Some(false)) => format!("{n}: not reachable"),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn each_os_opens_its_own_door() {
        assert_eq!(target("macos", "https://onemind.local"), Some(Target::Mount("https://onemind.local/dav/".into())));
        assert_eq!(target("linux", "https://onemind.local"), Some(Target::Url("davs://onemind.local/dav/".into())));
        assert_eq!(target("windows", "https://onemind.local"), Some(Target::Path(r"\\onemind.local\".into())));
    }

    fn shares() -> Value {
        serde_json::json!({"shares": [
            {"kind": "timemachine", "person_id": "zeus", "name": "zeus-timemachine", "state": "active"},
            {"kind": "home", "person_id": "alex", "name": "alex", "state": "active"},
            {"kind": "home", "person_id": "zeus", "name": "zeus", "state": "active"},
        ]})
    }

    #[test]
    fn the_persons_own_active_home_share_is_chosen() {
        assert_eq!(home_share(&shares(), Some("zeus")), Some("zeus".into()));
        assert_eq!(home_share(&shares(), Some("alex")), Some("alex".into()));
        assert_eq!(home_share(&shares(), Some("kim")), None);
    }

    #[test]
    fn without_an_id_only_a_single_home_share_is_taken() {
        assert_eq!(home_share(&shares(), None), None);
        let one = serde_json::json!({"shares": [{"kind": "home", "person_id": "zeus", "name": "zeus", "state": "active"}]});
        assert_eq!(home_share(&one, None), Some("zeus".into()));
    }

    #[test]
    fn a_share_that_is_still_applying_or_oddly_named_is_never_mounted() {
        let applying = serde_json::json!({"shares": [{"kind": "home", "person_id": "zeus", "name": "zeus", "state": "applying"}]});
        assert_eq!(home_share(&applying, Some("zeus")), None);
        let odd = serde_json::json!({"shares": [{"kind": "home", "person_id": "zeus", "name": "a\" b", "state": "active"}]});
        assert_eq!(home_share(&odd, Some("zeus")), None);
        assert_eq!(home_share(&serde_json::json!({}), None), None);
        assert_eq!(home_share(&serde_json::json!({"shares": "x"}), None), None);
    }

    #[test]
    fn the_smb_address_uses_the_paired_host_and_nothing_odd() {
        assert_eq!(smb_url("https://onemind.local", "zeus"), Some("smb://onemind.local/zeus".into()));
        assert_eq!(smb_url("https://home.mesh.example:8443/", "zeus"), Some("smb://home.mesh.example/zeus".into()));
        assert_eq!(smb_url("https://[fd00::1]", "zeus"), Some("smb://[fd00::1]/zeus".into()));
        assert_eq!(smb_url("https://onemind.local", "Zeus"), None);
        assert_eq!(smb_url("https://onemind.local", "a/b"), None);
        assert_eq!(smb_url("not a url", "zeus"), None);
        let script = mount_script(&smb_url("https://onemind.local", "zeus").unwrap());
        assert_eq!(script, Some("mount volume \"smb://onemind.local/zeus\"".into()));
    }

    #[test]
    fn the_port_and_plain_http_are_kept() {
        assert_eq!(target("macos", "https://box.local:8443/"), Some(Target::Mount("https://box.local:8443/dav/".into())));
        assert_eq!(target("linux", "http://127.0.0.1:8080"), Some(Target::Url("dav://127.0.0.1:8080/dav/".into())));
        assert_eq!(target("linux", "https://[fd00::1]"), Some(Target::Url("davs://[fd00::1]/dav/".into())));
        assert_eq!(target("windows", "https://[fd00::1]"), Some(Target::Path(r"\\fd00::1\".into())));
    }

    #[test]
    fn nothing_odd_reaches_the_script() {
        assert_eq!(target("macos", "ftp://box.local"), None);
        assert_eq!(target("macos", "not a url"), None);
        assert_eq!(mount_script("https://box.local/dav/"), Some("mount volume \"https://box.local/dav/\"".into()));
        assert_eq!(mount_script("https://x\" & do shell script \"id"), None);
    }

    #[test]
    fn labels_and_state() {
        assert_eq!(label("macos"), "Open in Finder");
        assert_eq!(label("windows"), "Open in Explorer");
        assert_eq!(label("linux"), "Open in Files");
        assert_eq!(state_line(None, None), "No box paired yet");
        assert_eq!(state_line(Some("Home box"), Some(true)), "Home box: online");
        assert_eq!(state_line(Some("Home box"), Some(false)), "Home box: not reachable");
        assert_eq!(state_line(Some("Home box"), None), "Home box: checking…");
    }
}
