// SPDX-License-Identifier: Apache-2.0
//! Saved boxes. The list (name, address) is a plain JSON file in the app's config folder;
//! the token for each box lives only in the OS keychain (macOS Keychain, Windows Credential
//! Manager), never in that file and never in the web view's storage.

use serde::{Deserialize, Serialize};
use std::path::PathBuf;
use std::sync::Mutex;

const KEYCHAIN_SERVICE: &str = "com.onemindos.desktop";

#[derive(Clone, Debug, Default, Serialize, Deserialize, PartialEq)]
pub struct SavedBox {
    /// Stable id: the box's hub node id from `GET /v1/instance`.
    pub id: String,
    pub name: String,
    /// Base URL, scheme + host + port, no path. Example: `https://onemind.local:8080`.
    pub url: String,
    /// True when the owner accepted plain HTTP to a non-loopback address (development boxes).
    #[serde(default)]
    pub insecure: bool,
    /// The box CA (DER, hex) pinned when the box was joined by its link or code (join.rs). Public
    /// data. When set, every request to this box trusts only this CA.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub ca_der: Option<String>,
    /// The box's mesh address (the join link's `alt`), used when the home address does not
    /// answer (path.rs). Public data; the same pinned CA is trusted on it.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub mesh_url: Option<String>,
    /// The box's LAN IP from the join link (`https://ip[:port]`): where the home path dials when the box's
    /// own name (`url`) does not answer (path::lan_hint_dial). TLS still names the box and trusts only the
    /// pinned CA. Public data; may be stale after a DHCP change, which is why it is never the home address.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub lan_hint: Option<String>,
    /// The owner's own domain and relay, as the box reports them (`GET /v1/mesh/reach`, `away`):
    /// addresses to dial when away. Public data; the app still trusts only the pinned CA there.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub domain_url: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub relay_url: Option<String>,
    /// The box's Headscale address, from the one-time key's `control_url` when this computer joined
    /// the mesh with the built-in client (meshd.rs). Public data.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub mesh_control: Option<String>,
    /// The name this computer joined the mesh under (the label the person typed).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub mesh_label: Option<String>,
    /// The built-in mesh client is switched on for this box (Settings, meshd.rs). At most one box.
    #[serde(default)]
    pub meshd_on: bool,
    /// `auto`, `lan`, `mesh`, `domain` or `relay` (path.rs).
    #[serde(default = "crate::path::default_pref")]
    pub path_pref: String,
    /// On the domain and relay paths: the addresses the away name resolved to at the last path
    /// choice (path::with_route). Never saved, never shown.
    #[serde(skip)]
    pub dial: Vec<std::net::SocketAddr>,
    /// When reached through the built-in mesh client: its loopback proxy (path::via_proxy). Never
    /// saved, never shown (the token stays in Rust).
    #[serde(skip)]
    pub proxy: Option<crate::meshd::ProxyCred>,
}

pub struct Store {
    path: PathBuf,
    boxes: Mutex<Vec<SavedBox>>,
}

impl Store {
    pub fn load(dir: PathBuf) -> Self {
        let path = dir.join("boxes.json");
        let boxes = std::fs::read(&path)
            .ok()
            .and_then(|b| serde_json::from_slice::<Vec<SavedBox>>(&b).ok())
            .unwrap_or_default();
        Store { path, boxes: Mutex::new(boxes) }
    }

    pub fn list(&self) -> Vec<SavedBox> {
        self.boxes.lock().unwrap().clone()
    }

    pub fn get(&self, id: &str) -> Option<SavedBox> {
        self.boxes.lock().unwrap().iter().find(|b| b.id == id).cloned()
    }

    pub fn upsert(&self, b: SavedBox) -> Result<(), String> {
        let mut boxes = self.boxes.lock().unwrap();
        boxes.retain(|x| x.id != b.id);
        boxes.push(b);
        self.write(&boxes)
    }

    pub fn remove(&self, id: &str) -> Result<(), String> {
        let mut boxes = self.boxes.lock().unwrap();
        boxes.retain(|x| x.id != id);
        self.write(&boxes)
    }

    fn write(&self, boxes: &[SavedBox]) -> Result<(), String> {
        if let Some(dir) = self.path.parent() {
            std::fs::create_dir_all(dir).map_err(|_| "config_write_failed".to_string())?;
        }
        let tmp = self.path.with_extension("json.tmp");
        let body = serde_json::to_vec_pretty(boxes).map_err(|_| "config_write_failed".to_string())?;
        std::fs::write(&tmp, body).map_err(|_| "config_write_failed".to_string())?;
        std::fs::rename(&tmp, &self.path).map_err(|_| "config_write_failed".to_string())
    }
}

fn entry(box_id: &str) -> Result<keyring::Entry, String> {
    keyring::Entry::new(KEYCHAIN_SERVICE, box_id).map_err(|_| "keychain_unavailable".to_string())
}

pub fn save_token(box_id: &str, token: &str) -> Result<(), String> {
    entry(box_id)?.set_password(token).map_err(|_| "keychain_write_failed".to_string())
}

pub fn token(box_id: &str) -> Option<String> {
    entry(box_id).ok()?.get_password().ok()
}

pub fn delete_token(box_id: &str) {
    for id in [box_id.to_string(), refresh_key(box_id)] {
        if let Ok(e) = entry(&id) {
            let _ = e.delete_credential();
        }
    }
}

/// The refresh token of a joined box sits next to its access token in the keychain.
fn refresh_key(box_id: &str) -> String {
    format!("{box_id}#refresh")
}

pub fn save_refresh(box_id: &str, token: &str) -> Result<(), String> {
    save_token(&refresh_key(box_id), token)
}

pub fn refresh_token(box_id: &str) -> Option<String> {
    token(&refresh_key(box_id))
}

/// Writes, reads and deletes one keychain item. `cargo test -- --ignored keychain_roundtrip`
#[cfg(test)]
mod live {
    #[test]
    #[ignore]
    fn keychain_roundtrip() {
        let id = "test-box-roundtrip";
        super::save_token(id, "not-a-real-token").expect("save");
        assert_eq!(super::token(id).as_deref(), Some("not-a-real-token"));
        super::delete_token(id);
        assert_eq!(super::token(id), None);
    }
}
