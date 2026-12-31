// SPDX-License-Identifier: Apache-2.0
//! The built-in mesh client (D-044 point 4, issue #1648): `onemind-meshd`, a sidecar bundled with the app
//! (cmd/onemind-meshd, built from the same pinned and hardened Tailscale source as the box's own client).
//! With it, this computer joins the box's own Headscale with no Tailscale app installed.
//!
//! How it is used:
//! - **Joining** keeps the box's existing flow (meshjoin.rs): `POST /v1/mesh/devices` files the request,
//!   an owner approves it, `POST /v1/mesh/devices/key` hands over the one-time key and the Headscale
//!   address once. The key goes to the sidecar in a file only this user can read, which the sidecar
//!   deletes as soon as it read it; it is never an argument, never logged and never shown.
//! - **The child.** One sidecar at a time, for one box. Its state lives under the app's data folder, so
//!   later starts need no key. It prints JSON lines on stdout (the loopback proxy address and its per-run
//!   token first, then each state); stderr is discarded, so nothing it says can reach a log. It exits
//!   when the app closes its stdin (quit, crash, unpair, the switch), and is killed if it lingers.
//! - **Reaching the box.** Direct first, exactly as before (path.rs). Only when no direct path answers and
//!   the sidecar is connected for that box does the app go through the sidecar's proxy (`decide`). The
//!   request then still goes through the one pinned client (join::pinned_client_proxied): TLS to the box's
//!   own name `hub.onemind.internal`, which the box certificate always carries, trusting only the pinned
//!   box CA. The proxy and the mesh only carry bytes; they are never trusted with the box's identity.

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::net::{IpAddr, SocketAddr};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use tokio::io::{AsyncBufReadExt, BufReader};
use tokio::process::{Child, ChildStdin, Command};

/// The sidecar's file name next to the app's executable (Tauri `bundle.externalBin` puts it there).
pub const BIN: &str = if cfg!(windows) { "onemind-meshd.exe" } else { "onemind-meshd" };
/// The user name in the proxy's Basic credentials (cmd/onemind-meshd/proxy.go ProxyUser).
pub const PROXY_USER: &str = "onemind";
/// The gateway's port on the mesh: the box's mesh policy lets people reach the hub on tcp:443
/// (core/onemind_core/mesh.py).
pub const GATEWAY_PORT: u16 = 443;

/// The bundled sidecar, looked up only next to the app's own executable, never on `PATH`.
pub fn binary() -> Option<PathBuf> {
    binary_in(std::env::current_exe().ok()?.parent()?)
}

pub fn binary_in(dir: &Path) -> Option<PathBuf> {
    let p = dir.join(BIN);
    p.is_file().then_some(p)
}

/// The proxy's address and per-run token. The token never leaves the Rust side.
#[derive(Clone, PartialEq, Eq)]
pub struct ProxyCred {
    pub addr: String,
    pub token: String,
}

impl std::fmt::Debug for ProxyCred {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("ProxyCred").field("addr", &self.addr).field("token", &"<hidden>").finish()
    }
}

/// The proxy must be on 127.0.0.1 with a real port.
pub fn proxy_addr_ok(a: &str) -> bool {
    a.parse::<SocketAddr>().is_ok_and(|s| s.ip() == IpAddr::from([127, 0, 0, 1]) && s.port() != 0)
}

fn token_ok(t: &str) -> bool {
    t.len() == 64 && t.bytes().all(|c| c.is_ascii_hexdigit())
}

/// A mesh address (100.64.0.0/10 or fd7a:115c:a1e0::/48), the only kind the sidecar reports.
pub fn mesh_ip(s: &str) -> bool {
    match s.parse::<IpAddr>() {
        Ok(IpAddr::V4(v)) => v.octets()[0] == 100 && (v.octets()[1] & 0xc0) == 64,
        Ok(IpAddr::V6(v)) => v.segments()[..3] == [0xfd7a, 0x115c, 0xa1e0],
        Err(_) => false,
    }
}

/// What the Settings row shows. Real state only: `off` until the sidecar runs.
#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Status {
    /// off | starting | needs_key | connecting | connected | stopped | error
    pub state: String,
    /// The box the sidecar is for.
    pub box_id: Option<String>,
    /// This computer's mesh address, when connected.
    pub ip: Option<String>,
    /// The sidecar's own reason code (`mesh_*`), for the last error it reported.
    pub reason: Option<String>,
    /// This build carries the sidecar.
    pub bundled: bool,
}

impl Status {
    pub fn off(bundled: bool) -> Self {
        Status { state: "off".into(), box_id: None, ip: None, reason: None, bundled }
    }
}

#[derive(Deserialize)]
struct Line {
    event: String,
    #[serde(default)]
    addr: String,
    #[serde(default)]
    token: String,
    #[serde(default)]
    state: String,
    #[serde(default)]
    ip: String,
    #[serde(default)]
    code: String,
}

const STATES: [&str; 5] = ["starting", "needs_key", "connecting", "connected", "stopped"];

fn reason_ok(c: &str) -> bool {
    c.len() <= 48 && c.starts_with("mesh_") && c.bytes().all(|b| b.is_ascii_lowercase() || b == b'_')
}

/// Apply one stdout line. Anything that is not a line the sidecar writes is ignored.
pub fn apply(status: &mut Status, proxy: &mut Option<ProxyCred>, line: &str) {
    let Ok(l) = serde_json::from_str::<Line>(line.trim()) else { return };
    match l.event.as_str() {
        "proxy" if proxy_addr_ok(&l.addr) && token_ok(&l.token) => *proxy = Some(ProxyCred { addr: l.addr, token: l.token }),
        "state" if STATES.contains(&l.state.as_str()) => {
            status.ip = (l.state == "connected" && mesh_ip(&l.ip)).then_some(l.ip);
            if l.state == "connected" {
                status.reason = None;
            }
            status.state = l.state;
        }
        "error" if reason_ok(&l.code) => status.reason = Some(l.code),
        _ => {}
    }
}

/// When the process ended: `error` with its reason if it reported one and never connected, else `stopped`.
pub fn ended(status: &mut Status, proxy: &mut Option<ProxyCred>) {
    status.state = if status.reason.is_some() && status.state != "connected" { "error" } else { "stopped" }.into();
    status.ip = None;
    *proxy = None;
}

/// The name this computer shows on the mesh: the person's label as one lower-case DNS label.
pub fn hostname_for(label: &str) -> String {
    let mut out = String::new();
    for c in label.chars().flat_map(char::to_lowercase) {
        if c.is_ascii_alphanumeric() {
            out.push(c);
        } else if !out.ends_with('-') && !out.is_empty() {
            out.push('-');
        }
    }
    let out: String = out.trim_matches('-').chars().take(63).collect();
    let out = out.trim_end_matches('-').to_string();
    if out.is_empty() { "onemind-desktop".into() } else { out }
}

/// The node's state folder for one box: a hash of the box id, so the id never becomes a path.
pub fn state_dir(data: &Path, box_id: &str) -> PathBuf {
    let h = Sha256::digest(box_id.as_bytes());
    data.join("mesh").join(h[..8].iter().map(|b| format!("{b:02x}")).collect::<String>())
}

/// The sidecar's arguments. The control URL must be a plain HTTPS address (meshjoin::control_ok); the
/// sidecar checks it again and refuses company hosts. No key and no token is ever an argument.
pub fn args(control: &str, state: &Path, key_file: Option<&Path>, ca_file: Option<&Path>, hostname: &str) -> Result<Vec<String>, &'static str> {
    if !crate::meshjoin::control_ok(control) {
        return Err("mesh_control_refused");
    }
    if !state.is_absolute() {
        return Err("mesh_state_dir");
    }
    let mut a = vec![
        "--login-server".to_string(),
        control.trim_end_matches('/').to_string(),
        "--state-dir".into(),
        state.display().to_string(),
        "--box-port".into(),
        GATEWAY_PORT.to_string(),
        "--hostname".into(),
        hostname_for(hostname),
    ];
    if let Some(k) = key_file {
        a.extend(["--auth-key-file".into(), k.display().to_string()]);
    }
    if let Some(c) = ca_file {
        a.extend(["--ca-file".into(), c.display().to_string()]);
    }
    Ok(a)
}

/// The name the owner's relay carries for the box's Headscale (the relay routes only this name and
/// hub.onemind.internal; NETWORKING.md §4.4).
pub const CONTROL_NAME: &str = "control.onemind.internal";

/// `--control-via`: away from home through the owner's own relay, the sidecar reaches the box's Headscale at the
/// relay (`away.relay` of GET /v1/mesh/reach, saved as `relay_url`), still pinned to the box CA for the control name
/// (cmd/onemind-meshd/via.go refuses any relay that presents anything else). Only when the control URL is the
/// name the relay carries; a control URL on the owner's own public name needs no relay.
pub fn control_via(control: &str, relay_url: Option<&str>) -> Option<String> {
    let (host, _) = crate::path::host_port(control.trim_end_matches('/'))?;
    if host != CONTROL_NAME {
        return None;
    }
    let (relay, _) = crate::path::host_port(relay_url?.trim_end_matches('/'))?;
    (!relay.is_empty() && !relay.contains(['/', '@', ' ']) && relay != CONTROL_NAME).then_some(relay)
}

/// Standard base64 with padding.
pub fn b64(der: &[u8]) -> String {
    const T: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::new();
    for ch in der.chunks(3) {
        let n = (u32::from(ch[0]) << 16) | (u32::from(*ch.get(1).unwrap_or(&0)) << 8) | u32::from(*ch.get(2).unwrap_or(&0));
        for i in 0..4 {
            out.push(if i <= ch.len() { T[((n >> (18 - 6 * i)) & 63) as usize] as char } else { '=' });
        }
    }
    out
}

/// The box CA (DER) as PEM, for the sidecar's `--ca-file`.
pub fn ca_pem(der: &[u8]) -> String {
    let mut pem = String::from("-----BEGIN CERTIFICATE-----\n");
    for line in b64(der).as_bytes().chunks(64) {
        pem.push_str(std::str::from_utf8(line).unwrap_or_default());
        pem.push('\n');
    }
    pem.push_str("-----END CERTIFICATE-----\n");
    pem
}

/// How to reach a box this time.
#[derive(Debug, PartialEq)]
pub enum Reach {
    /// A direct path answered: no proxy.
    Direct,
    /// No direct path answered and the sidecar is connected for this box: through its proxy.
    Mesh(ProxyCred),
    /// Neither: the reason the person sees.
    Unreachable(&'static str),
}

/// Direct first; the mesh only when direct failed and the sidecar is connected for this very box.
pub fn decide(direct_ok: bool, status: &Status, proxy: Option<&ProxyCred>, box_id: &str) -> Reach {
    if direct_ok {
        return Reach::Direct;
    }
    if status.box_id.as_deref() != Some(box_id) {
        return Reach::Unreachable("meshd_off");
    }
    match (status.state.as_str(), proxy) {
        ("connected", Some(p)) => Reach::Mesh(p.clone()),
        ("starting" | "connecting" | "connected", _) => Reach::Unreachable("meshd_connecting"),
        ("needs_key", _) => Reach::Unreachable("meshd_needs_key"),
        ("error", _) => Reach::Unreachable("meshd_error"),
        _ => Reach::Unreachable("meshd_off"),
    }
}

struct Inner {
    status: Status,
    proxy: Option<ProxyCred>,
    child: Option<Child>,
    stdin: Option<ChildStdin>,
    /// Bumped on every start and stop, so a reader of an old child never touches the new state.
    gen: u64,
}

/// The one sidecar child and what it last said.
pub struct Meshd {
    inner: Arc<Mutex<Inner>>,
    bundled: bool,
}

pub type OnChange = Arc<dyn Fn(Status) + Send + Sync>;

impl Meshd {
    pub fn new(bundled: bool) -> Self {
        Meshd { inner: Arc::new(Mutex::new(Inner { status: Status::off(bundled), proxy: None, child: None, stdin: None, gen: 0 })), bundled }
    }

    pub fn status(&self) -> Status {
        self.inner.lock().unwrap().status.clone()
    }

    /// The proxy, only while connected for this box.
    pub fn proxy_for(&self, box_id: &str) -> Option<ProxyCred> {
        let i = self.inner.lock().unwrap();
        (i.status.state == "connected" && i.status.box_id.as_deref() == Some(box_id)).then(|| i.proxy.clone()).flatten()
    }

    /// Start the sidecar for a box (stopping any other first). `program` and `args` are fixed by the
    /// caller (binary() and args()); stdout is read for state, stderr discarded.
    pub fn start(&self, program: &Path, args: &[String], box_id: &str, on_change: OnChange) -> Result<(), String> {
        self.stop();
        let mut child = Command::new(program)
            .args(args)
            .stdin(std::process::Stdio::piped())
            .stdout(std::process::Stdio::piped())
            .stderr(std::process::Stdio::null())
            .kill_on_drop(true)
            .spawn()
            .map_err(|_| "meshd_start_failed".to_string())?;
        let (Some(stdout), stdin) = (child.stdout.take(), child.stdin.take()) else {
            let _ = child.start_kill();
            return Err("meshd_start_failed".into());
        };
        let gen = {
            let mut i = self.inner.lock().unwrap();
            i.gen += 1;
            i.status = Status { state: "starting".into(), box_id: Some(box_id.to_string()), ip: None, reason: None, bundled: self.bundled };
            i.proxy = None;
            i.child = Some(child);
            i.stdin = stdin;
            on_change(i.status.clone());
            i.gen
        };
        let inner = self.inner.clone();
        tauri::async_runtime::spawn(async move {
            let mut lines = BufReader::new(stdout).lines();
            while let Ok(Some(line)) = lines.next_line().await {
                let snap = {
                    let mut i = inner.lock().unwrap();
                    if i.gen != gen {
                        return;
                    }
                    let Inner { status, proxy, .. } = &mut *i;
                    apply(status, proxy, &line);
                    status.clone()
                };
                on_change(snap);
            }
            let snap = {
                let mut i = inner.lock().unwrap();
                if i.gen != gen {
                    return;
                }
                let Inner { status, proxy, .. } = &mut *i;
                ended(status, proxy);
                i.stdin = None;
                if let Some(mut c) = i.child.take() {
                    let _ = c.start_kill();
                }
                i.status.clone()
            };
            on_change(snap);
        });
        Ok(())
    }

    /// Stop the sidecar: close its stdin (it shuts down on its own) and kill it if it is still there
    /// after three seconds. The state is `off` at once and the proxy is forgotten.
    pub fn stop(&self) {
        let (child, stdin) = {
            let mut i = self.inner.lock().unwrap();
            i.gen += 1;
            i.status = Status::off(self.bundled);
            i.proxy = None;
            (i.child.take(), i.stdin.take())
        };
        drop(stdin);
        if let Some(mut c) = child {
            tauri::async_runtime::spawn(async move {
                if tokio::time::timeout(std::time::Duration::from_secs(3), c.wait()).await.is_err() {
                    let _ = c.start_kill();
                    let _ = c.wait().await;
                }
            });
        }
    }

    /// At app exit there is no time to wait: close stdin and kill now.
    pub fn stop_now(&self) {
        let mut i = self.inner.lock().unwrap();
        i.gen += 1;
        i.stdin = None;
        if let Some(mut c) = i.child.take() {
            let _ = c.start_kill();
        }
        i.status = Status::off(self.bundled);
        i.proxy = None;
    }

    /// Stop it only when it runs for this box (unpair).
    pub fn stop_for(&self, box_id: &str) -> bool {
        let mine = self.inner.lock().unwrap().status.box_id.as_deref() == Some(box_id);
        if mine {
            self.stop();
        }
        mine
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const TOKEN: &str = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";

    fn connected(box_id: &str) -> (Status, ProxyCred) {
        let s = Status { state: "connected".into(), box_id: Some(box_id.into()), ip: Some("100.64.0.7".into()), reason: None, bundled: true };
        (s, ProxyCred { addr: "127.0.0.1:50000".into(), token: TOKEN.into() })
    }

    #[test]
    fn direct_first_then_the_mesh_only_when_connected_for_this_box() {
        let (s, p) = connected("b1");
        assert_eq!(decide(true, &s, Some(&p), "b1"), Reach::Direct, "direct ok: no proxy");
        assert_eq!(decide(false, &s, Some(&p), "b1"), Reach::Mesh(p.clone()), "direct failed, mesh connected: proxy");
        assert_eq!(decide(false, &s, Some(&p), "b2"), Reach::Unreachable("meshd_off"), "never another box's mesh");
        assert_eq!(decide(false, &Status::off(true), None, "b1"), Reach::Unreachable("meshd_off"), "mesh off: a clear error");
        let mut c = s.clone();
        c.state = "connecting".into();
        assert_eq!(decide(false, &c, Some(&p), "b1"), Reach::Unreachable("meshd_connecting"));
        c.state = "needs_key".into();
        assert_eq!(decide(false, &c, None, "b1"), Reach::Unreachable("meshd_needs_key"));
        c.state = "error".into();
        assert_eq!(decide(false, &c, None, "b1"), Reach::Unreachable("meshd_error"));
        assert_eq!(decide(false, &s, None, "b1"), Reach::Unreachable("meshd_connecting"), "connected without a proxy yet");
    }

    #[test]
    fn lines_update_the_state_and_bad_lines_are_ignored() {
        let mut s = Status::off(true);
        let mut p = None;
        apply(&mut s, &mut p, &format!(r#"{{"event":"proxy","addr":"127.0.0.1:50001","token":"{TOKEN}"}}"#));
        assert_eq!(p.as_ref().map(|p| p.addr.as_str()), Some("127.0.0.1:50001"));
        for bad in [
            format!(r#"{{"event":"proxy","addr":"0.0.0.0:50001","token":"{TOKEN}"}}"#),
            format!(r#"{{"event":"proxy","addr":"192.0.2.1:50001","token":"{TOKEN}"}}"#),
            r#"{"event":"proxy","addr":"127.0.0.1:50002","token":"short"}"#.to_string(),
            "not json".to_string(),
            r#"{"event":"state","state":"pwned"}"#.to_string(),
            r#"{"event":"error","code":"rm -rf"}"#.to_string(),
        ] {
            apply(&mut s, &mut p, &bad);
        }
        assert_eq!(p.as_ref().map(|p| p.addr.as_str()), Some("127.0.0.1:50001"), "a bad proxy line never replaces a good one");
        assert_eq!(s.state, "off");
        assert_eq!(s.reason, None);
        apply(&mut s, &mut p, r#"{"event":"error","code":"mesh_control_error"}"#);
        apply(&mut s, &mut p, r#"{"event":"state","state":"connected","ip":"100.64.0.7","box":"100.64.0.1:443"}"#);
        assert_eq!((s.state.as_str(), s.ip.as_deref(), s.reason.as_deref()), ("connected", Some("100.64.0.7"), None));
        apply(&mut s, &mut p, r#"{"event":"state","state":"connected","ip":"8.8.8.8"}"#);
        assert_eq!(s.ip, None, "only a mesh address is shown");
        let dbg = format!("{:?}", p.unwrap());
        assert!(!dbg.contains(TOKEN), "the token never shows in Debug output: {dbg}");
    }

    #[test]
    fn an_ending_process_is_an_error_only_when_it_said_why_and_never_connected() {
        let mut s = Status { state: "starting".into(), reason: Some("mesh_key_refused".into()), ..Status::off(true) };
        let mut p = Some(ProxyCred { addr: "127.0.0.1:1".into(), token: TOKEN.into() });
        ended(&mut s, &mut p);
        assert_eq!((s.state.as_str(), p), ("error", None));
        let mut s = Status { state: "connected".into(), ..Status::off(true) };
        ended(&mut s, &mut None);
        assert_eq!(s.state, "stopped");
    }

    #[test]
    fn the_relay_is_named_only_for_the_control_name_it_carries() {
        let c = "https://control.onemind.internal:8444";
        assert_eq!(control_via(c, Some("https://relay.example.net")).as_deref(), Some("relay.example.net"));
        assert_eq!(control_via(c, Some("https://relay.example.net:443/")).as_deref(), Some("relay.example.net"));
        assert_eq!(control_via(c, None), None, "no relay: nothing changes");
        assert_eq!(control_via("https://mesh.example.org", Some("https://relay.example.net")), None, "the owner's own public name needs no relay");
        assert_eq!(control_via(c, Some("http://relay.example.net")), None);
        assert_eq!(control_via(c, Some("https://user@relay.example.net")), None);
    }

    #[test]
    fn arguments_carry_no_secret_and_refuse_a_bad_control_url() {
        // Platform-absolute paths: args() refuses a relative state folder, and "/data" is not absolute on Windows.
        let state = std::env::temp_dir().join("mesh").join("ab");
        let key = state.join("key");
        let a = args("https://control.onemind.internal:8444", &state, Some(&key), None, "Zeus MacBook (work)").unwrap();
        let (st, k) = (state.to_string_lossy().to_string(), key.to_string_lossy().to_string());
        assert_eq!(
            a,
            vec!["--login-server", "https://control.onemind.internal:8444", "--state-dir", st.as_str(), "--box-port", "443", "--hostname", "zeus-macbook-work", "--auth-key-file", k.as_str()]
        );
        assert!(!a.iter().any(|x| x.contains("hskey") || x.contains("token")), "no secret is ever an argument");
        assert_eq!(args("http://control.onemind.internal:8444", &state, None, None, "x"), Err("mesh_control_refused"));
        assert_eq!(args("", &state, None, None, "x"), Err("mesh_control_refused"));
        assert_eq!(args("https://c.example", Path::new("rel"), None, None, "x"), Err("mesh_state_dir"));
        assert_eq!(hostname_for("  ¿?  "), "onemind-desktop");
        assert_eq!(hostname_for(&"a".repeat(80)).len(), 63);
    }

    #[test]
    fn state_folders_and_pem() {
        let data = std::env::temp_dir().join("onemind-data");
        let d = state_dir(&data, "../../etc");
        assert!(d.starts_with(data.join("mesh")) && !d.to_string_lossy().contains(".."));
        assert_eq!(d.parent(), Some(data.join("mesh").as_path()), "one folder per box, directly under mesh/");
        assert_ne!(state_dir(&data, "a"), state_dir(&data, "b"));
        assert_eq!(ca_pem(b"Man"), "-----BEGIN CERTIFICATE-----\nTWFu\n-----END CERTIFICATE-----\n");
        assert_eq!(ca_pem(b"Ma"), "-----BEGIN CERTIFICATE-----\nTWE=\n-----END CERTIFICATE-----\n");
        assert_eq!(ca_pem(b"M"), "-----BEGIN CERTIFICATE-----\nTQ==\n-----END CERTIFICATE-----\n");
        assert!(mesh_ip("100.64.0.1") && mesh_ip("100.127.255.255") && mesh_ip("fd7a:115c:a1e0::1"));
        assert!(!mesh_ip("100.128.0.1") && !mesh_ip("100.63.0.1") && !mesh_ip("192.0.2.1") && !mesh_ip("x"));
    }

    #[test]
    fn the_sidecar_is_looked_up_only_next_to_the_app() {
        let dir = std::env::temp_dir().join(format!("onemind-meshd-bin-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        assert_eq!(binary_in(&dir), None);
        std::fs::write(dir.join(BIN), b"").unwrap();
        assert_eq!(binary_in(&dir), Some(dir.join(BIN)));
        let _ = std::fs::remove_dir_all(&dir);
    }

    // The child lifecycle, with /bin/sh standing in for the sidecar process: it prints the lines the
    // sidecar prints and, like it, exits when its stdin closes.
    #[cfg(unix)]
    async fn wait_for(m: &Meshd, want: &str) -> Status {
        for _ in 0..200 {
            let s = m.status();
            if s.state == want {
                return s;
            }
            tokio::time::sleep(std::time::Duration::from_millis(20)).await;
        }
        panic!("state never became {want}: {:?}", m.status());
    }

    #[cfg(unix)]
    #[tokio::test]
    async fn the_child_connects_stops_with_its_stdin_and_never_leaks_the_token() {
        let script = format!(
            r#"echo '{{"event":"proxy","addr":"127.0.0.1:50003","token":"{TOKEN}"}}'; echo '{{"event":"state","state":"starting"}}'; echo '{{"event":"state","state":"connected","ip":"100.64.0.9"}}'; cat >/dev/null; echo gone > "$0""#
        );
        let marker = std::env::temp_dir().join(format!("onemind-meshd-gone-{}", std::process::id()));
        let _ = std::fs::remove_file(&marker);
        let seen = Arc::new(Mutex::new(Vec::<String>::new()));
        let log = seen.clone();
        let m = Meshd::new(true);
        m.start(Path::new("/bin/sh"), &["-c".into(), script, marker.display().to_string()], "b1", Arc::new(move |s: Status| log.lock().unwrap().push(serde_json::to_string(&s).unwrap())))
            .unwrap();
        let s = wait_for(&m, "connected").await;
        assert_eq!((s.box_id.as_deref(), s.ip.as_deref()), (Some("b1"), Some("100.64.0.9")));
        assert_eq!(m.proxy_for("b1").map(|p| p.addr), Some("127.0.0.1:50003".into()));
        assert_eq!(m.proxy_for("b2"), None);
        assert!(!m.stop_for("b2"), "unpairing another box leaves it running");
        assert!(m.stop_for("b1"));
        assert_eq!(m.status(), Status::off(true));
        assert_eq!(m.proxy_for("b1"), None);
        for _ in 0..200 {
            if marker.exists() {
                break;
            }
            tokio::time::sleep(std::time::Duration::from_millis(20)).await;
        }
        assert!(marker.exists(), "the child exits on its own once its stdin closes");
        let _ = std::fs::remove_file(&marker);
        assert!(seen.lock().unwrap().iter().all(|l| !l.contains(TOKEN)), "status updates never carry the token");
    }

    #[cfg(unix)]
    #[tokio::test]
    async fn a_child_that_dies_reports_its_reason() {
        let m = Meshd::new(true);
        let script = r#"echo '{"event":"error","code":"mesh_key_refused"}'; exit 1"#.to_string();
        m.start(Path::new("/bin/sh"), &["-c".into(), script], "b1", Arc::new(|_| {})).unwrap();
        let s = wait_for(&m, "error").await;
        assert_eq!(s.reason.as_deref(), Some("mesh_key_refused"));
        assert_eq!(m.proxy_for("b1"), None);
        assert!(m.start(Path::new("/nonexistent/onemind-meshd"), &[], "b1", Arc::new(|_| {})).is_err());
        assert_eq!(m.status().state, "off");
    }
}
