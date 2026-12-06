// SPDX-License-Identifier: Apache-2.0
//! Which way the app reaches a box (Lane H, H1, and the founder's away-from-home order of
//! 2026-12-02): the home network (`url`), the box's own Headscale mesh (`mesh_url`, the join link's
//! `alt`), the owner's own domain (`domain_url`) and the owner's own relay (`relay_url`). The last two
//! are told to the app by the box itself (`GET /v1/mesh/reach`, `away`) over a pinned connection.
//!
//! Every path is the same box behind the same certificate authority, so every request goes through
//! the one pinned client (join::pinned_client_via): no path is trusted more than another, and a path
//! that fails the pin is simply down. The domain and relay paths are only a different way *in*: the
//! app dials their address but still speaks TLS to the box's own name (`hub.onemind.internal`, which
//! the box certificate always carries), so a domain or relay that is not the box (or that terminates
//! TLS itself with any other certificate) cannot answer. Nothing about the domain or relay is trusted.
//!
//! The person can leave the choice on "auto" (the order below, first that answers) or fix it to one
//! path; the UI shows the path in use as a badge.

use serde::Serialize;
use std::net::SocketAddr;

use crate::{address, joinlink, store::SavedBox};

pub const AUTO: &str = "auto";
pub const LAN_PREF: &str = "lan";
pub const MESH_PREF: &str = "mesh";
pub const DOMAIN_PREF: &str = "domain";
pub const RELAY_PREF: &str = "relay";

/// The name the app speaks TLS to on the domain and relay paths. The box CA issues the gateway
/// certificate for it on every box (core/onemind_core/ca.py gateway_names), and it never resolves
/// on the public internet, so a resolver cannot send it anywhere: the app resolves it itself.
pub const AWAY_TLS_NAME: &str = "hub.onemind.internal";

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Route {
    Lan,
    Mesh,
    Domain,
    Relay,
}

/// The order "auto" tries: home first (fastest, works with no internet), then the box's own mesh,
/// then the owner's domain, then the owner's relay.
pub const ORDER: [Route; 4] = [Route::Lan, Route::Mesh, Route::Domain, Route::Relay];

impl Route {
    pub fn pref(self) -> &'static str {
        match self {
            Route::Lan => LAN_PREF,
            Route::Mesh => MESH_PREF,
            Route::Domain => DOMAIN_PREF,
            Route::Relay => RELAY_PREF,
        }
    }

    pub fn from_pref(p: &str) -> Option<Route> {
        ORDER.into_iter().find(|r| r.pref() == p)
    }

    /// The domain and relay paths dial an address the box told the app, with the box's own TLS name.
    pub fn is_away_dial(self) -> bool {
        matches!(self, Route::Domain | Route::Relay)
    }
}

pub fn default_pref() -> String {
    AUTO.to_string()
}

pub fn pref_valid(p: &str) -> bool {
    p == AUTO || Route::from_pref(p).is_some()
}

/// The box's address for a path, `None` when it has none.
pub fn address_of(b: &SavedBox, r: Route) -> Option<&str> {
    match r {
        Route::Lan => Some(b.url.as_str()),
        Route::Mesh => b.mesh_url.as_deref(),
        Route::Domain => b.domain_url.as_deref(),
        Route::Relay => b.relay_url.as_deref(),
    }
}

/// The paths to try, in order: auto tries every path the box has; a fixed choice only that one
/// (none when the box has no address for it, so the box then shows as not reachable).
pub fn candidates(b: &SavedBox) -> Vec<Route> {
    match Route::from_pref(&b.path_pref) {
        Some(r) => address_of(b, r).map(|_| vec![r]).unwrap_or_default(),
        None => ORDER.into_iter().filter(|r| address_of(b, *r).is_some()).collect(),
    }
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

/// The home address and LAN hint to keep after a join by link (#1719). The link's hub is the box's LAN IP
/// (dialled first: many computers cannot resolve `.local`), but DHCP can move it, so the saved home address
/// is the box's own `.local` name (the link's `mdns`, on the hub's port), unique per box and carried by its
/// certificate. The IP is kept as `lan_hint`, the home path's fallback (lan_hint_dial). A link without a
/// name (older boxes) or a typed code keeps what home_for gives, with no hint.
pub fn home_for_join(joined_via: &str, mesh: Option<&str>, link: &str) -> (String, Option<String>) {
    let parsed = joinlink::parse(link.trim()).ok();
    let hub = parsed.as_ref().and_then(|l| address::normalize(&l.hub, false).ok()).map(|(h, _)| h);
    let Some(hub) = hub else { return (joined_via.to_string(), None) };
    let name = parsed
        .filter(|l| !l.mdns.is_empty())
        .and_then(|l| address::normalize(&format!("https://{}{}", l.mdns, port_suffix(&hub)), false).ok())
        .map(|(n, _)| n);
    let home_lan = [Some(hub.as_str()), name.as_deref()].contains(&Some(joined_via)) || mesh == Some(joined_via);
    match name {
        Some(name) if home_lan => {
            let hint = (name != hub && ip_host(&hub).is_some()).then_some(hub);
            (name, hint)
        }
        _ => (home_for(joined_via, mesh, &hub), None),
    }
}

fn port_suffix(base: &str) -> String {
    match host_port(base) {
        Some((_, 443)) | None => String::new(),
        Some((_, p)) => format!(":{p}"),
    }
}

/// The IP address a `https://host[:port]` base names, `None` when its host is a name.
fn ip_host(base: &str) -> Option<std::net::IpAddr> {
    let (h, _) = host_port(base)?;
    h.trim_start_matches('[').trim_end_matches(']').parse().ok()
}

/// Where the home path dials when the box's name does not answer: the LAN IP the join link gave, while
/// TLS still names (and the pinned CA still checks) the box's own name. Empty when the box has no hint
/// or its home address is already an IP.
pub fn lan_hint_dial(b: &SavedBox) -> Vec<SocketAddr> {
    if ip_host(&b.url).is_some() {
        return Vec::new();
    }
    match b.lan_hint.as_deref().and_then(|h| Some((ip_host(h)?, host_port(h)?.1))) {
        Some((ip, port)) => vec![SocketAddr::new(ip, port)],
        None => Vec::new(),
    }
}

/// An away address the box reported (`away.domain` or `away.relay` of `GET /v1/mesh/reach`): kept
/// only when it is `https://host[:port]` with nothing else (the join link's strict rules), and not
/// one of the box's own home or mesh addresses. Anything else is dropped, never repaired.
pub fn away_from_box(v: Option<&str>, b: &SavedBox) -> Option<String> {
    let u = joinlink::https_base(v?.trim())?;
    let host = host_port(&u)?.0;
    let known = [Some(b.url.as_str()), b.mesh_url.as_deref()];
    (host != AWAY_TLS_NAME && !known.contains(&Some(u.as_str()))).then_some(u)
}

/// `https://host[:port]` to (host, port), 443 when the address names none.
pub fn host_port(base: &str) -> Option<(String, u16)> {
    let rest = base.strip_prefix("https://")?;
    match rest.rsplit_once(':') {
        Some((h, p)) => Some((h.to_string(), p.parse().ok()?)),
        None => Some((rest.to_string(), 443)),
    }
}

/// The URL the app requests on a domain or relay path: the box's own TLS name on the away port.
pub fn away_url(port: u16) -> String {
    if port == 443 { format!("https://{AWAY_TLS_NAME}") } else { format!("https://{AWAY_TLS_NAME}:{port}") }
}

/// The box as seen over `route`: same box, address swapped. On the domain and relay paths `dial`
/// holds the addresses the away name resolved to (empty: that path is down); on the home path, the LAN
/// hint when the box's name did not answer (empty: the name itself).
pub fn with_route(b: &SavedBox, route: Route, dial: &[SocketAddr]) -> SavedBox {
    let mut v = b.clone();
    v.dial.clear();
    match route {
        // The home path keeps the box's own name; with a dial it connects to the LAN hint (lan_hint_dial).
        Route::Lan => v.dial = dial.to_vec(),
        Route::Mesh => {
            if let Some(m) = &b.mesh_url {
                v.url = m.clone();
            }
        }
        Route::Domain | Route::Relay => {
            if let Some((_, port)) = address_of(b, route).and_then(host_port) {
                v.url = away_url(port);
                v.dial = dial.to_vec();
            }
        }
    }
    v
}

/// The box through the built-in mesh client's proxy (meshd.rs): the box's own TLS name on the
/// gateway's mesh port, sent through the loopback proxy, which maps that name to the box's mesh
/// address. Same box, same pin: only the way in changes.
pub fn via_proxy(b: &SavedBox, p: crate::meshd::ProxyCred) -> SavedBox {
    let mut v = b.clone();
    v.dial.clear();
    v.url = away_url(crate::meshd::GATEWAY_PORT);
    v.proxy = Some(p);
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
            ca_der: Some("00".into()),
            mesh_url: mesh.map(str::to_string),
            path_pref: default_pref(),
            ..Default::default()
        }
    }

    fn every_path() -> SavedBox {
        let mut b = boxed(Some("https://hub.onemind.internal:8443"));
        b.domain_url = Some("https://box.example.org:8443".into());
        b.relay_url = Some("https://relay.example.net".into());
        b
    }

    #[test]
    fn auto_tries_home_then_mesh_then_domain_then_relay() {
        assert_eq!(candidates(&every_path()), vec![Route::Lan, Route::Mesh, Route::Domain, Route::Relay]);
        let mut b = every_path();
        b.mesh_url = None;
        assert_eq!(candidates(&b), vec![Route::Lan, Route::Domain, Route::Relay]);
        assert_eq!(candidates(&boxed(None)), vec![Route::Lan]);
    }

    #[test]
    fn a_fixed_choice_tries_only_that_path_and_nothing_when_the_box_has_none() {
        let mut b = every_path();
        for r in ORDER {
            b.path_pref = r.pref().into();
            assert_eq!(candidates(&b), vec![r]);
        }
        let mut b = boxed(None);
        b.path_pref = DOMAIN_PREF.into();
        assert!(candidates(&b).is_empty());
    }

    #[test]
    fn preference_words() {
        for p in ["auto", "lan", "mesh", "domain", "relay"] {
            assert!(pref_valid(p), "{p}");
        }
        assert!(!pref_valid("") && !pref_valid("wifi") && !pref_valid("MESH") && !pref_valid("tailscale"));
    }

    #[test]
    fn route_swaps_only_the_address() {
        let b = boxed(Some("https://box.mesh.example:8443"));
        assert_eq!(with_route(&b, Route::Lan, &[]), b);
        let m = with_route(&b, Route::Mesh, &[]);
        assert_eq!(m.url, "https://box.mesh.example:8443");
        assert_eq!(m.id, b.id);
        assert_eq!(m.ca_der, b.ca_der);
        // No mesh address: the mesh view is the home view, never an invented address.
        assert_eq!(with_route(&boxed(None), Route::Mesh, &[]).url, "https://onemind.local:8443");
    }

    #[test]
    fn domain_and_relay_dial_their_address_but_speak_to_the_box_name() {
        let b = every_path();
        let dial: Vec<SocketAddr> = vec![SocketAddr::from(([192, 0, 2, 7], 8443))];
        let d = with_route(&b, Route::Domain, &dial);
        assert_eq!(d.url, "https://hub.onemind.internal:8443");
        assert_eq!(d.dial, dial);
        assert_eq!(d.ca_der, b.ca_der, "the same pin on every path");
        let r = with_route(&b, Route::Relay, &dial);
        assert_eq!(r.url, "https://hub.onemind.internal");
        // Back home: nothing of the away dial is left over.
        assert!(with_route(&d, Route::Lan, &[]).dial.is_empty());
    }

    #[test]
    fn away_addresses_from_the_box_are_strict() {
        let b = every_path();
        assert_eq!(away_from_box(Some("https://Box.Example.org:8443/"), &b).as_deref(), Some("https://box.example.org:8443"));
        assert_eq!(away_from_box(Some("https://203.0.113.9"), &b).as_deref(), Some("https://203.0.113.9"));
        for bad in [
            "http://box.example.org",
            "https://box.example.org/path",
            &format!("https://user{}box.example.org", '@'),
            "https://box.example.org:0",
            "https://box.example.org?x=1",
            "https://hub.onemind.internal:8443",
            "https://onemind.local:8443",
            "https://hub.onemind.internal:8443/",
            "",
            "javascript:alert(1)",
        ] {
            assert_eq!(away_from_box(Some(bad), &b), None, "{bad}");
        }
        assert_eq!(away_from_box(None, &b), None);
    }

    #[test]
    fn the_built_in_mesh_speaks_to_the_box_name_with_the_same_pin() {
        let b = every_path();
        let p = crate::meshd::ProxyCred { addr: "127.0.0.1:50000".into(), token: "t".into() };
        let v = via_proxy(&b, p.clone());
        assert_eq!(v.url, "https://hub.onemind.internal");
        assert_eq!(v.proxy, Some(p));
        assert_eq!((v.id.as_str(), v.ca_der.as_ref()), (b.id.as_str(), b.ca_der.as_ref()), "same box, same pin");
        assert!(v.dial.is_empty());
        assert_eq!(with_route(&b, Route::Lan, &[]).proxy, None, "the other paths never use the proxy");
    }

    #[test]
    fn host_and_port() {
        assert_eq!(host_port("https://a.example:8443"), Some(("a.example".into(), 8443)));
        assert_eq!(host_port("https://a.example"), Some(("a.example".into(), 443)));
        assert_eq!(host_port("http://a.example"), None);
    }

    #[test]
    fn home_address_stays_home_when_joined_over_the_mesh() {
        let mesh = Some("https://box.mesh.example:8443");
        assert_eq!(home_for("https://box.mesh.example:8443", mesh, "https://onemind.local:8443"), "https://onemind.local:8443");
        assert_eq!(home_for("https://192.0.2.5:8443", mesh, "https://192.0.2.5:8443"), "https://192.0.2.5:8443");
    }

    // #1719: the join QR's hub is the box's LAN IP (dialled first: many computers cannot resolve .local), but
    // that IP changes with DHCP. The saved home address is the box's own .local name; the IP stays a hint.
    fn link(hub: &str, mdns: &str, alt: &str) -> String {
        let alt = if alt.is_empty() { String::new() } else { format!("&alt={alt}") };
        format!("onemind-join:v2?hub={hub}{alt}&mdns={mdns}&ca={CA}&code=ABCD-EFGH-JKMN&kind=desktop")
    }

    #[test]
    fn a_join_over_the_lan_ip_saves_the_box_name_as_home_and_the_ip_as_a_hint() {
        let l = link("https://192.0.2.21", "onemind-3vx8hd.local", "");
        assert_eq!(home_for_join("https://192.0.2.21", None, &l), ("https://onemind-3vx8hd.local".to_string(), Some("https://192.0.2.21".to_string())));
        // Joined over the name itself: the same home, the same hint.
        assert_eq!(home_for_join("https://onemind-3vx8hd.local", None, &l).0, "https://onemind-3vx8hd.local");
        // The hub's port goes with the name, as join::target dials it.
        let l = link("https://192.0.2.21:8443", "onemind-3vx8hd.local", "");
        assert_eq!(home_for_join("https://192.0.2.21:8443", None, &l), ("https://onemind-3vx8hd.local:8443".to_string(), Some("https://192.0.2.21:8443".to_string())));
    }

    #[test]
    fn a_join_over_the_mesh_still_saves_the_box_name_as_home() {
        let l = link("https://192.0.2.21", "onemind-3vx8hd.local", "https://box.mesh.example:8443");
        let mesh = Some("https://box.mesh.example:8443");
        assert_eq!(home_for_join("https://box.mesh.example:8443", mesh, &l), ("https://onemind-3vx8hd.local".to_string(), Some("https://192.0.2.21".to_string())));
    }

    #[test]
    fn a_link_without_a_name_or_with_a_named_hub_keeps_the_hub_and_no_hint() {
        let old = format!("onemind-join:v2?hub=https://onemind.local&ca={CA}&code=ABCD-EFGH-JKMN&kind=desktop");
        assert_eq!(home_for_join("https://onemind.local", None, &old), ("https://onemind.local".to_string(), None));
        let named = link("https://onemind-3vx8hd.local", "onemind-3vx8hd.local", "");
        assert_eq!(home_for_join("https://onemind-3vx8hd.local", None, &named), ("https://onemind-3vx8hd.local".to_string(), None));
        // A typed code (no link): the address the person typed.
        assert_eq!(home_for_join("https://192.0.2.21", None, ""), ("https://192.0.2.21".to_string(), None));
    }

    #[test]
    fn the_home_path_falls_back_to_the_ip_hint_but_still_speaks_to_the_box_name() {
        let mut b = boxed(None);
        b.url = "https://onemind-3vx8hd.local".into();
        b.lan_hint = Some("https://192.0.2.21".into());
        let dial = lan_hint_dial(&b);
        assert_eq!(dial, vec![SocketAddr::from(([192, 0, 2, 21], 443))]);
        let v = with_route(&b, Route::Lan, &dial);
        assert_eq!(v.url, "https://onemind-3vx8hd.local", "the TLS name stays the box's own: the pinned CA is checked against it");
        assert_eq!(v.dial, dial);
        assert_eq!(v.ca_der, b.ca_der);
        // A hint that is not an IP, or a home address that is already an IP: nothing to dial.
        b.lan_hint = Some("https://box.example".into());
        assert!(lan_hint_dial(&b).is_empty());
        b.url = "https://192.0.2.30".into();
        b.lan_hint = Some("https://192.0.2.21".into());
        assert!(lan_hint_dial(&b).is_empty());
        assert!(lan_hint_dial(&boxed(None)).is_empty());
    }

    #[test]
    fn mesh_address_comes_only_from_a_good_link() {
        let link = format!("onemind-join:v2?hub=https://192.0.2.5:8443&alt=https://box.mesh.example:8443&mdns=onemind.local&ca={CA}&code=ABCD-EFGH-JKMN&kind=desktop");
        assert_eq!(mesh_from_link(&link).as_deref(), Some("https://box.mesh.example:8443"));
        assert_eq!(mesh_from_link("not a link"), None);
        let none = format!("onemind-join:v2?hub=https://192.0.2.5:8443&ca={CA}&code=ABCD-EFGH-JKMN&kind=desktop");
        assert_eq!(mesh_from_link(&none), None);
        let same = format!("onemind-join:v2?hub=https://192.0.2.5:8443&alt=https://192.0.2.5:8443&ca={CA}&code=ABCD-EFGH-JKMN&kind=desktop");
        assert_eq!(mesh_from_link(&same), None);
    }
}
