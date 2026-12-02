// SPDX-License-Identifier: Apache-2.0
//! Which way the app reaches a box (Lane H, H1): the home network (`url`, found by mDNS or the
//! join link's hub address) or the box's mesh address (`mesh_url`, the join link's `alt`, used
//! when away). Both are the same box with the same CA, so both go through the one pinned client
//! (join::pinned_client): the mesh path is never trusted more than the home one, and a path that
//! fails the pin is simply down. The person can leave the choice on "auto" (home first, mesh when
//! home does not answer) or fix it to one path; the UI shows the path in use as a badge.

use serde::Serialize;

use crate::{address, joinlink, store::SavedBox};

pub const AUTO: &str = "auto";
pub const LAN_PREF: &str = "lan";
pub const MESH_PREF: &str = "mesh";

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Route {
    Lan,
    Mesh,
}

pub fn default_pref() -> String {
    AUTO.to_string()
}

pub fn pref_valid(p: &str) -> bool {
    matches!(p, AUTO | LAN_PREF | MESH_PREF)
}

/// The mesh address of a desktop join link: its `alt`, only when it is HTTPS and not the home
/// address itself. A link without one gives `None`: the box then has a single path.
pub fn mesh_from_link(link: &str) -> Option<String> {
    let l = joinlink::parse(link.trim()).ok()?;
    if l.alt.is_empty() {
        return None;
    }
    let (alt, insecure) = address::normalize(&l.alt, false).ok()?;
    let (hub, _) = address::normalize(&l.hub, false).ok()?;
    (!insecure && alt.starts_with("https://") && alt != hub).then_some(alt)
}

/// The home address to keep as `url`: the link's hub, even when the join itself went over the
/// mesh address (so "home network" always names the home address).
pub fn home_for(joined_via: &str, mesh: Option<&str>, hub: &str) -> String {
    if mesh == Some(joined_via) { hub.to_string() } else { joined_via.to_string() }
}

/// The path to use, from the person's preference and which paths answered. `None` when the
/// preferred path is down: the caller keeps the last path and the box shows as not reachable.
pub fn pick(pref: &str, has_mesh: bool, lan_up: bool, mesh_up: bool) -> Option<Route> {
    match pref {
        LAN_PREF => lan_up.then_some(Route::Lan),
        MESH_PREF => (has_mesh && mesh_up).then_some(Route::Mesh),
        _ if lan_up => Some(Route::Lan),
        _ if has_mesh && mesh_up => Some(Route::Mesh),
        _ => None,
    }
}

/// The box as seen over `route`: same box, address swapped.
pub fn with_route(b: &SavedBox, route: Route) -> SavedBox {
    let mut v = b.clone();
    if route == Route::Mesh {
        if let Some(m) = &b.mesh_url {
            v.url = m.clone();
        }
    }
    v
}

#[cfg(test)]
mod tests {
    use super::*;

    const CA: &str = "aa11aa11aa11aa11aa11aa11aa11aa11aa11aa11aa11aa11aa11aa11aa11aa11";

    fn boxed(mesh: Option<&str>) -> SavedBox {
        SavedBox {
            id: "b1".into(),
            name: "Home".into(),
            url: "https://onemind.local:8443".into(),
            insecure: false,
            ca_der: Some("00".into()),
            mesh_url: mesh.map(str::to_string),
            path_pref: default_pref(),
        }
    }

    #[test]
    fn auto_prefers_home_then_mesh() {
        assert_eq!(pick(AUTO, true, true, true), Some(Route::Lan));
        assert_eq!(pick(AUTO, true, false, true), Some(Route::Mesh));
        assert_eq!(pick(AUTO, true, false, false), None);
    }

    #[test]
    fn auto_without_mesh_never_picks_mesh() {
        assert_eq!(pick(AUTO, false, false, true), None);
    }

    #[test]
    fn fixed_choice_is_kept_even_when_the_other_path_is_up() {
        assert_eq!(pick(LAN_PREF, true, false, true), None);
        assert_eq!(pick(MESH_PREF, true, true, false), None);
        assert_eq!(pick(MESH_PREF, true, true, true), Some(Route::Mesh));
        assert_eq!(pick(MESH_PREF, false, true, true), None);
    }

    #[test]
    fn preference_words() {
        assert!(pref_valid("auto") && pref_valid("lan") && pref_valid("mesh"));
        assert!(!pref_valid("") && !pref_valid("wifi") && !pref_valid("MESH"));
    }

    #[test]
    fn route_swaps_only_the_address() {
        let b = boxed(Some("https://box.mesh.example:8443"));
        assert_eq!(with_route(&b, Route::Lan), b);
        let m = with_route(&b, Route::Mesh);
        assert_eq!(m.url, "https://box.mesh.example:8443");
        assert_eq!(m.id, b.id);
        assert_eq!(m.ca_der, b.ca_der);
        // No mesh address: the mesh view is the home view, never an invented address.
        assert_eq!(with_route(&boxed(None), Route::Mesh).url, "https://onemind.local:8443");
    }

    #[test]
    fn home_address_stays_home_when_joined_over_the_mesh() {
        let mesh = Some("https://box.mesh.example:8443");
        assert_eq!(home_for("https://box.mesh.example:8443", mesh, "https://onemind.local:8443"), "https://onemind.local:8443");
        assert_eq!(home_for("https://10.0.0.5:8443", mesh, "https://10.0.0.5:8443"), "https://10.0.0.5:8443");
    }

    #[test]
    fn mesh_address_comes_only_from_a_good_link() {
        let link = format!("onemind-join:v2?hub=https://10.0.0.5:8443&alt=https://box.mesh.example:8443&mdns=onemind.local&ca={CA}&code=ABCD-EFGH-JKMN&kind=desktop");
        assert_eq!(mesh_from_link(&link).as_deref(), Some("https://box.mesh.example:8443"));
        assert_eq!(mesh_from_link("not a link"), None);
        let none = format!("onemind-join:v2?hub=https://10.0.0.5:8443&ca={CA}&code=ABCD-EFGH-JKMN&kind=desktop");
        assert_eq!(mesh_from_link(&none), None);
        let same = format!("onemind-join:v2?hub=https://10.0.0.5:8443&alt=https://10.0.0.5:8443&ca={CA}&code=ABCD-EFGH-JKMN&kind=desktop");
        assert_eq!(mesh_from_link(&same), None);
    }
}
