// SPDX-License-Identifier: Apache-2.0
//! OneMind desktop client v1: a menu-bar / tray app that finds boxes, pairs with a token kept in
//! the OS keychain, shows box status, raises native notifications from the person's inbox and
//! from pending approvals, follows the box's live event stream, and lets the owner approve or
//! deny a request after seeing its exact plan. Approvals that need a passkey finish in the
//! browser on the box's own page (approvals.rs explains why). A notification never approves.

mod address;
mod api;
mod approvals;
mod controls;
mod dictation;
mod deeplink;
mod bar;
mod disc;
mod biometric;
mod discovery;
mod events;
mod files;
mod hub;
mod inbox;
mod join;
mod joinlink;
mod manage;
mod meshd;
mod meshjoin;
mod path;
mod shortcut;
mod store;
mod updates;

use serde::Serialize;
use serde_json::json;
use std::collections::{HashMap, HashSet};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem, Submenu};
use tauri::Wry;
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, PhysicalPosition, Rect, State, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent};
use tauri_plugin_autostart::ManagerExt as AutostartExt;
use tauri_plugin_global_shortcut::{GlobalShortcutExt, Shortcut, ShortcutState};
use tauri_plugin_deep_link::DeepLinkExt;
use tauri_plugin_notification::NotificationExt;
use tauri_plugin_opener::OpenerExt;

const POLL: Duration = Duration::from_secs(20);
/// At most one event-triggered refresh per box per second.
const WAKE_GAP: Duration = Duration::from_secs(1);

/// The tray menu's first line ("Needs you: 3"). Linux trays show no title or tooltip text and send
/// no click events, so the menu is where the count lives there.
struct NeedsItem(MenuItem<Wry>);
/// The tray line with the first box's connection state ("Home box: online"), files.rs.
struct StateItem(MenuItem<Wry>);
/// The disc state the tray icon shows now, so the icon is only redrawn when it changes (disc.rs).
struct TrayDisc(Mutex<Option<disc::Disc>>);

struct App {
    store: store::Store,
    /// The owner's Touch ID choice for deeper actions (biometric.rs).
    deep: biometric::Prefs,
    http: reqwest::Client,
    last: Mutex<HashMap<String, api::Status>>,
    /// Keys of what a banner was already raised for (inbox::banners).
    notified: Mutex<HashSet<String>>,
    /// Boxes whose inbox was read once this session (the start-up backlog is one summary).
    inbox_primed: Mutex<HashSet<String>>,
    /// Boxes with a live `/v1/events` stream right now.
    live: Mutex<HashSet<String>>,
    followers: Mutex<HashMap<String, tauri::async_runtime::JoinHandle<()>>>,
    /// One refresh at a time per box, so a slow poll cannot overwrite the newer status an event
    /// just fetched (and so banner bookkeeping always sees statuses in order).
    refreshing: Mutex<HashMap<String, Arc<tokio::sync::Mutex<()>>>>,
    /// The path each box is reached over right now, with the addresses a domain or relay path
    /// dials (path.rs). Absent: not decided yet (home).
    route: Mutex<HashMap<String, (path::Route, Vec<std::net::SocketAddr>)>>,
    /// When each box's away addresses (`GET /v1/mesh/reach`) were last read.
    reach_read: Mutex<HashMap<String, Instant>>,
    /// The box the hub window shows, and that window's cookies (hub.rs).
    hub_box: Mutex<Option<String>>,
    hub_jar: hub::Jar,
    /// Choices that belong to this computer (the global key), and where they are saved.
    prefs: Mutex<shortcut::Prefs>,
    config_dir: std::path::PathBuf,
    /// Held while a refresh token is traded (renew_token).
    renewing: tokio::sync::Mutex<()>,
    /// The built-in mesh client (meshd.rs), and the boxes reached through it right now.
    meshd: meshd::Meshd,
    via_meshd: Mutex<HashSet<String>>,
    /// The app's own data folder: the mesh node's state lives under it.
    data_dir: std::path::PathBuf,
}

#[derive(Serialize)]
struct BoxView {
    #[serde(flatten)]
    saved: store::SavedBox,
    has_token: bool,
    /// True while the box's event stream is open (updates arrive within seconds).
    live: bool,
    /// The path in use: `lan`, `mesh`, `domain` or `relay` (path.rs).
    route: path::Route,
    status: Option<api::Status>,
}

/// A saved box and its keychain token, or the error code the UI explains.
fn box_and_token(app: &App, id: &str) -> Result<(store::SavedBox, String), String> {
    let b = current(app, &app.store.get(id).ok_or("unknown_box")?);
    let t = store::token(&b.id).ok_or("token_missing")?;
    Ok((b, t))
}

/// The client for one box: a box joined by its link or code trusts only its pinned CA (join.rs);
/// a box paired with a pasted token keeps the shared client. A pin that no longer loads fails
/// closed: the box is then unreachable, never reached without the pin.
///
/// Through the built-in mesh client (`b.proxy`, path::via_proxy) the same pinned CA and the same name
/// check apply (join::pinned_client_proxied); a box without a pinned CA is never reached that way.
fn http_for(app: &App, b: &store::SavedBox, stream: bool) -> Result<reqwest::Client, String> {
    match (&b.ca_der, &b.proxy) {
        (Some(hex), Some(p)) => join::pinned_client_proxied(&join::from_hex(hex).ok_or("ca_invalid")?, stream, p),
        (None, Some(_)) => Err("hub_needs_join".into()),
        (Some(hex), None) => join::pinned_client_via(&join::from_hex(hex).ok_or("ca_invalid")?, stream, &b.url, &b.dial),
        (None, None) if stream => Ok(api::stream_client()),
        (None, None) => Ok(app.http.clone()),
    }
}

/// The box over the path in use now (the last one `routed` chose; home before the first choice).
fn current(app: &App, b: &store::SavedBox) -> store::SavedBox {
    if app.via_meshd.lock().unwrap().contains(&b.id) {
        if let Some(p) = app.meshd.proxy_for(&b.id) {
            return path::via_proxy(b, p);
        }
    }
    let (r, dial) = app.route.lock().unwrap().get(&b.id).cloned().unwrap_or((path::Route::Lan, Vec::new()));
    path::with_route(b, r, &dial)
}

fn route_of(app: &App, id: &str) -> path::Route {
    app.route.lock().unwrap().get(id).map(|(r, _)| *r).unwrap_or(path::Route::Lan)
}

/// The addresses a domain or relay path dials: its host resolved here (2 s at most). Empty when the
/// name does not resolve, which makes that path down.
async fn resolve_away(addr: &str) -> Vec<std::net::SocketAddr> {
    let Some((host, port)) = path::host_port(addr) else { return Vec::new() };
    let found = tokio::time::timeout(Duration::from_secs(2), tokio::net::lookup_host((host.as_str(), port))).await;
    match found {
        Ok(Ok(addrs)) => addrs.take(8).collect(),
        _ => Vec::new(),
    }
}

/// Choose the path for a box: try the paths its preference allows, in path::ORDER, over the pinned
/// client, and keep the first that answers. A box with only its home address is not probed. When no
/// allowed path answers, the last path stays (the status then reports the box as not reachable).
///
/// Last, only when no direct path answered: the built-in mesh client, when it is connected for this
/// box (meshd::decide), over the same pinned client.
async fn routed(app: &App, b: &store::SavedBox) -> store::SavedBox {
    let tries = path::candidates(b);
    let embedded = app.meshd.proxy_for(&b.id);
    let hint = path::lan_hint_dial(b);
    if tries == [path::Route::Lan] && b.path_pref == path::AUTO && embedded.is_none() && hint.is_empty() {
        app.via_meshd.lock().unwrap().remove(&b.id);
        return b.clone();
    }
    for r in tries {
        // The home path tries the box's own name, then its LAN hint (#1719); the away paths their resolved address.
        let dials = match path::address_of(b, r) {
            Some(a) if r.is_away_dial() => vec![resolve_away(a).await],
            _ if r == path::Route::Lan && !hint.is_empty() => vec![Vec::new(), hint.clone()],
            _ => vec![Vec::new()],
        };
        for dial in dials {
            if r.is_away_dial() && dial.is_empty() {
                continue;
            }
            let view = path::with_route(b, r, &dial);
            let Ok(http) = http_for(app, &view, false) else { return current(app, b) };
            if discovery::probe(&http, &view.url).await {
                app.via_meshd.lock().unwrap().remove(&b.id);
                app.route.lock().unwrap().insert(b.id.clone(), (r, dial));
                return view;
            }
        }
    }
    let mesh_allowed = b.path_pref == path::AUTO || b.path_pref == path::MESH_PREF;
    if let (true, meshd::Reach::Mesh(p)) = (mesh_allowed, meshd::decide(false, &app.meshd.status(), embedded.as_ref(), &b.id)) {
        let view = path::via_proxy(b, p);
        if let Ok(http) = http_for(app, &view, false) {
            if discovery::probe(&http, &view.url).await {
                app.via_meshd.lock().unwrap().insert(b.id.clone());
                app.route.lock().unwrap().insert(b.id.clone(), (path::Route::Mesh, Vec::new()));
                return view;
            }
        }
    }
    app.via_meshd.lock().unwrap().remove(&b.id);
    current(app, b)
}

/// Read the owner's domain and relay (`GET /v1/mesh/reach`, `away`) from the box, at most every ten
/// minutes, and keep them when they changed. A box without the route has neither. Any other failure
/// keeps what is saved: an address is only ever replaced by what the box itself says.
async fn learn_away(app: &App, b: &store::SavedBox, http: &reqwest::Client, token: &str) {
    {
        let mut read = app.reach_read.lock().unwrap();
        if read.get(&b.id).is_some_and(|t| t.elapsed() < Duration::from_secs(600)) {
            return;
        }
        read.insert(b.id.clone(), Instant::now());
    }
    let away = match api::get(http, &b.url, Some(token), "/v1/mesh/reach").await {
        Ok(Some(v)) => v.get("away").cloned().unwrap_or_default(),
        Ok(None) => serde_json::Value::Null, // the box has no such route yet
        Err(_) => return,
    };
    let Some(mut saved) = app.store.get(&b.id) else { return };
    let field = |k: &str| path::away_from_box(away.get(k).and_then(|v| v.as_str()), &saved);
    let (domain, relay) = (field("domain"), field("relay"));
    if (domain.as_ref(), relay.as_ref()) != (saved.domain_url.as_ref(), saved.relay_url.as_ref()) {
        saved.domain_url = domain;
        saved.relay_url = relay;
        let _ = app.store.upsert(saved);
    }
}

fn me_of(app: &App, id: &str) -> Option<approvals::Me> {
    app.last.lock().unwrap().get(id).and_then(|s| s.me.clone())
}

// ---- commands (the only things the web view can call) ----

#[tauri::command]
fn list_boxes(app: State<'_, App>) -> Vec<BoxView> {
    let last = app.last.lock().unwrap();
    let live = app.live.lock().unwrap();
    let route = app.route.lock().unwrap();
    app.store
        .list()
        .into_iter()
        .map(|b| BoxView {
            has_token: store::token(&b.id).is_some(),
            live: live.contains(&b.id),
            route: route.get(&b.id).map(|(r, _)| *r).unwrap_or(path::Route::Lan),
            status: last.get(&b.id).cloned(),
            saved: b,
        })
        .collect()
}

#[tauri::command]
async fn discover(app: State<'_, App>) -> Result<Vec<discovery::Found>, String> {
    let mut found = tauri::async_runtime::spawn_blocking(|| discovery::browse(Duration::from_millis(2500)))
        .await
        .unwrap_or_default();
    if !found.iter().any(|f| f.url.contains(discovery::WELL_KNOWN)) {
        for url in discovery::well_known_candidates() {
            if discovery::probe(&app.http, &url).await {
                found.push(discovery::Found {
                    name: discovery::WELL_KNOWN.into(),
                    url,
                    instance_id: None,
                    via: "well_known".into(),
                });
                break;
            }
        }
    }
    Ok(found)
}

#[tauri::command]
async fn pair(app_handle: AppHandle, app: State<'_, App>, url: String, token: String, allow_insecure: bool) -> Result<store::SavedBox, String> {
    let (base, insecure) = address::normalize(&url, allow_insecure).map_err(|e| e.code().to_string())?;
    let token = token.trim().to_string();
    if token.is_empty() {
        return Err("token_missing".into());
    }
    let inst = api::get(&app.http, &base, Some(&token), "/v1/instance")
        .await
        .map_err(|e| e.code())?
        .ok_or_else(|| "not_a_onemind_box".to_string())?;
    let id = inst
        .get("hub_node_id")
        .and_then(|v| v.as_str())
        .filter(|s| !s.is_empty())
        .map(str::to_string)
        .unwrap_or_else(|| base.clone());
    let name = inst.get("name").and_then(|v| v.as_str()).unwrap_or("OneMind").to_string();
    store::save_token(&id, &token)?;
    let saved = store::SavedBox { id, name, url: base, insecure, path_pref: path::default_pref(), ..Default::default() };
    app.store.upsert(saved.clone())?;
    refresh_one(&app_handle, &saved).await;
    ensure_followers(&app_handle);
    Ok(saved)
}

/// Join a box by its link or a typed code (issue #717): pin its CA, sign in over the pinned
/// connection, keep both tokens in the keychain. Nothing is sent before the CA matches the pin.
#[tauri::command]
async fn join_box(app_handle: AppHandle, app: State<'_, App>, input: join::JoinInput, sign_in: join::SignIn) -> Result<store::SavedBox, String> {
    let target = join::target(&input)?;
    let (base, der) = join::pin(&join::probe_client(), &target).await?;
    // The address that answered may be the LAN IP or the mesh one; the saved home address is the box's own
    // .local name, with the IP kept only as a hint (#1719: DHCP moves the IP, the name stays).
    let mesh_url = path::mesh_from_link(&input.link);
    let (home, lan_hint) = if input.link.trim().is_empty() {
        (path::home_for(&base, mesh_url.as_deref(), &target.bases[0]), None)
    } else {
        path::home_for_join(&base, mesh_url.as_deref(), &input.link)
    };
    let pinned = join::pinned_client(&der, false)?;
    let tokens = join::sign_in(&pinned, &base, &sign_in).await?;
    let inst = api::get(&pinned, &base, Some(&tokens.access_token), "/v1/instance")
        .await
        .map_err(|e| e.code())?
        .ok_or_else(|| "not_a_onemind_box".to_string())?;
    let id = inst
        .get("hub_node_id")
        .and_then(|v| v.as_str())
        .filter(|s| !s.is_empty())
        .map(str::to_string)
        .unwrap_or_else(|| base.clone());
    let name = inst.get("name").and_then(|v| v.as_str()).unwrap_or("OneMind").to_string();
    store::save_token(&id, &tokens.access_token)?;
    store::save_refresh(&id, &tokens.refresh_token)?;
    let ca_der = Some(der.iter().map(|x| format!("{x:02x}")).collect());
    let saved = store::SavedBox { id, name, url: home, lan_hint, ca_der, mesh_url, path_pref: path::default_pref(), ..Default::default() };
    app.store.upsert(saved.clone())?;
    refresh_one(&app_handle, &saved).await;
    ensure_followers(&app_handle);
    Ok(saved)
}

/// Choose how this box is reached: `auto`, or one path (`lan`, `mesh`, `domain`, `relay`). Applies at once.
#[tauri::command]
async fn set_path(app_handle: AppHandle, app: State<'_, App>, id: String, pref: String) -> Result<(), String> {
    if !path::pref_valid(&pref) {
        return Err("invalid_path".into());
    }
    let mut b = app.store.get(&id).ok_or("unknown_box")?;
    if let Some(r) = path::Route::from_pref(&pref) {
        if path::address_of(&b, r).is_none() {
            return Err(format!("no_{}_address", r.pref()));
        }
    }
    b.path_pref = pref;
    app.store.upsert(b.clone())?;
    refresh_one(&app_handle, &b).await;
    Ok(())
}

#[tauri::command]
fn remove_box(app_handle: AppHandle, app: State<'_, App>, id: String) -> Result<(), String> {
    // Unpairing ends this computer's mesh node for the box and forgets its state.
    app.meshd.stop_for(&id);
    app.via_meshd.lock().unwrap().remove(&id);
    let _ = std::fs::remove_dir_all(meshd::state_dir(&app.data_dir, &id));
    store::delete_token(&id);
    app.store.remove(&id)?;
    app.last.lock().unwrap().remove(&id);
    app.inbox_primed.lock().unwrap().remove(&id);
    app.refreshing.lock().unwrap().remove(&id);
    app.route.lock().unwrap().remove(&id);
    app.reach_read.lock().unwrap().remove(&id);
    ensure_followers(&app_handle);
    update_tray(&app_handle);
    Ok(())
}

#[tauri::command]
async fn refresh(app_handle: AppHandle, app: State<'_, App>) -> Result<(), String> {
    for b in app.store.list() {
        refresh_one(&app_handle, &b).await;
    }
    Ok(())
}

#[tauri::command]
fn open_dashboard(app_handle: AppHandle, app: State<'_, App>, id: String) -> Result<(), String> {
    let b = current(&app, &app.store.get(&id).ok_or("unknown_box")?);
    // A browser cannot dial the domain or relay path with the box's own name; the hub window can.
    if route_of(&app, &id).is_away_dial() {
        return Err("away_use_hub".into());
    }
    app_handle.opener().open_url(&b.url, None::<&str>).map_err(|_| "open_failed".to_string())
}

// ---- the hub window (hub.rs, Lane H2) ----

/// Only a box joined by link or code has a pinned CA; the hub window refuses any other box rather
/// than load it without the pin.
fn hub_ready(b: &store::SavedBox) -> bool {
    b.ca_der.is_some() && b.url.starts_with("https://")
}

/// Answers one request of the hub window's scheme over the pinned connection of the box shown, signed in
/// with this person's own token from the keychain (hub.rs: single sign-on). When the box refuses the
/// token, it is renewed once with the refresh token and the request is asked again.
async fn hub_answer(app_handle: &AppHandle, req: tauri::http::Request<Vec<u8>>) -> tauri::http::Response<Vec<u8>> {
    let app = app_handle.state::<App>();
    let Some(id) = app.hub_box.lock().unwrap().clone() else { return hub::plain(404, "no_box") };
    let Some(saved) = app.store.get(&id) else { return hub::plain(404, "unknown_box") };
    let b = current(&app, &saved);
    if !hub_ready(&b) {
        return hub::plain(403, "needs_pinned_box");
    }
    let (Ok(http), Ok(plain_http)) = (http_for(&app, &b, hub::wants_stream(req.headers())), http_for(&app, &b, false)) else {
        return hub::plain(503, "ca_invalid");
    };
    let token = store::token(&b.id);
    let resp = hub::forward(&http, &b.url, &app.hub_jar, token.as_deref(), &req).await;
    if resp.status() != 401 {
        return resp;
    }
    match renew_token(&app, &b, &plain_http, token.as_deref()).await {
        Some(fresh) => hub::forward(&http, &b.url, &app.hub_jar, Some(&fresh), &req).await,
        None => resp,
    }
}

/// Show the hub window for a box, creating it on first use. The window has no Tauri permissions.
fn open_hub_for(app_handle: &AppHandle, id: &str) -> Result<(), String> {
    open_hub_at(app_handle, id, None)
}

/// The same, landing on a dashboard path (`/apps/<id>/<route>`, from `hub::link_path`). A window that
/// is already open moves there without reloading, through the page's own history, so nothing the
/// person had open is lost.
fn open_hub_at(app_handle: &AppHandle, id: &str, path: Option<&str>) -> Result<(), String> {
    let app = app_handle.state::<App>();
    let b = app.store.get(id).ok_or("unknown_box")?;
    if !hub_ready(&b) {
        return Err("hub_needs_join".into());
    }
    let changed = {
        let mut cur = app.hub_box.lock().unwrap();
        let changed = cur.as_deref() != Some(id);
        *cur = Some(id.to_string());
        changed
    };
    if changed {
        app.hub_jar.clear();
    }
    let base = hub::window_url();
    let url: tauri::Url = format!("{}{}", base.trim_end_matches('/'), path.unwrap_or("/")).parse().map_err(|_| "open_failed".to_string())?;
    if let Some(w) = app_handle.get_webview_window(hub::LABEL) {
        if changed {
            w.navigate(url).map_err(|_| "open_failed".to_string())?;
        } else if let Some(p) = path {
            let _ = w.eval(hub::goto_script(p));
        }
        let _ = w.show();
        let _ = w.set_focus();
        return Ok(());
    }
    let w = WebviewWindowBuilder::new(app_handle, hub::LABEL, WebviewUrl::External(url))
        .title("OneMind")
        .inner_size(1280.0, 820.0)
        .min_inner_size(640.0, 480.0)
        .on_navigation(hub::allowed_navigation)
        .initialization_script(hub::sso_script())
        .build()
        .map_err(|_| "open_failed".to_string())?;
    hub_presence(app_handle, true);
    let h = app_handle.clone();
    w.on_window_event(move |e| {
        if matches!(e, WindowEvent::Destroyed) {
            hub_presence(&h, false);
        }
    });
    Ok(())
}

/// Open the dashboard inside the app (passkey approvals stay in the browser: `open_approvals`).
#[tauri::command]
fn open_hub(app_handle: AppHandle, id: String) -> Result<(), String> {
    open_hub_for(&app_handle, &id)
}

/// Open the item a search hit or a link points at, inside the hub window. The link must be an app
/// deep link of the plain form (`hub::link_path`); anything else is refused.
#[tauri::command]
fn open_hub_link(app_handle: AppHandle, id: String, link: String) -> Result<(), String> {
    let path = hub::link_path(&link).ok_or("link_refused")?;
    open_hub_at(&app_handle, &id, Some(&path))
}

/// Run a script in the hub window of the box in use, opening the window first if it is closed (the
/// page needs a moment to load, so a fresh window gets the script after a short wait). Without a joined
/// box it opens the popover so the person can join one.
fn with_hub(app_handle: &AppHandle, script: String) {
    let app = app_handle.state::<App>();
    let shown = app.hub_box.lock().unwrap().clone();
    let id = shown.or_else(|| app.store.list().into_iter().find(hub_ready).map(|b| b.id));
    let fresh = app_handle.get_webview_window(hub::LABEL).is_none();
    match id.map(|i| open_hub_for(app_handle, &i)) {
        Some(Ok(())) => {
            let h = app_handle.clone();
            tauri::async_runtime::spawn(async move {
                if fresh {
                    tokio::time::sleep(Duration::from_millis(1500)).await;
                }
                if let Some(w) = h.get_webview_window(hub::LABEL) {
                    let _ = w.eval(script);
                }
            });
        }
        _ => toggle_popover(app_handle, None),
    }
}

/// The shortcut for the dashboard's run bar (the global key, Option+Space, Command+K): show the hub
/// window of the box in use, then focus the bar.
fn focus_runbar(app_handle: &AppHandle) {
    with_hub(app_handle, hub::RUNBAR_SCRIPT.to_string());
}

// ---- links and banner clicks (deeplink.rs) ----

/// The box a link is about: the one the banner named, else (for an approval) the box that has that
/// request waiting, else the box in the hub window, else the first box that can open the hub.
fn link_box(app: &App, hint: Option<&str>, approval: Option<&str>) -> Option<String> {
    if let Some(h) = hint.filter(|h| app.store.get(h).is_some()) {
        return Some(h.to_string());
    }
    if let Some(a) = approval {
        let last = app.last.lock().unwrap();
        if let Some(id) = app.store.list().into_iter().map(|b| b.id).find(|id| last.get(id).is_some_and(|s| s.pending.iter().any(|p| p.id == a))) {
            return Some(id);
        }
    }
    let shown = app.hub_box.lock().unwrap().clone();
    shown.or_else(|| app.store.list().into_iter().find(hub_ready).map(|b| b.id)).or_else(|| app.store.list().into_iter().next().map(|b| b.id))
}

/// Open what a `onemind://` link (from a banner click, Mail, Messages or the phone) points at. Unknown or
/// unsafe links do nothing. A link only shows something: a card, a page, a form.
fn route_link(app_handle: &AppHandle, raw: &str, box_hint: Option<&str>) {
    let Some(target) = deeplink::parse(raw) else { return };
    let app = app_handle.state::<App>();
    match target {
        deeplink::Target::Approval(action) => {
            show_popover(app_handle);
            if let Some(id) = link_box(&app, box_hint, Some(&action)) {
                let _ = app_handle.emit("open-approval", json!({ "box_id": id, "action_id": action }));
            }
        }
        deeplink::Target::Hub(path) => match link_box(&app, box_hint, None) {
            Some(id) if open_hub_at(app_handle, &id, Some(&path)).is_ok() => {}
            _ => show_popover(app_handle),
        },
        deeplink::Target::Space(n) => go_space(app_handle, n),
        deeplink::Target::Needs => show_popover(app_handle),
        deeplink::Target::Join(link) => {
            show_popover(app_handle);
            let _ = app_handle.emit("join-link", json!({ "link": link }));
        }
    }
}

// ---- the floating OneMind bar (bar.rs) ----

/// The global key: show the small bar over whatever app is in front, or hide it again. With no box joined
/// there is nothing to show, so the popover opens to start joining.
fn toggle_bar(app_handle: &AppHandle) {
    let Some(w) = app_handle.get_webview_window(bar::LABEL) else { return focus_runbar(app_handle) };
    if w.is_visible().unwrap_or(false) {
        let _ = w.hide();
        return;
    }
    if app_handle.state::<App>().store.list().is_empty() {
        return toggle_popover(app_handle, None);
    }
    let _ = w.center();
    let _ = w.show();
    let _ = w.set_focus();
    let _ = w.emit("shown", ());
}

/// The box the bar reads: the one the hub window shows, else the first saved box with a token.
fn bar_box(app: &App) -> Option<store::SavedBox> {
    let shown = app.hub_box.lock().unwrap().clone().and_then(|id| app.store.get(&id));
    shown.or_else(|| app.store.list().into_iter().find(|b| store::token(&b.id).is_some()))
}

/// Everything the bar shows, from what the boxes last reported plus one read of the brief. Nothing is
/// invented: a missing piece is left out or explained.
#[tauri::command]
async fn bar_state(app: State<'_, App>, zone: String) -> Result<bar::BarView, String> {
    let (all, key): (Vec<api::Status>, String) = (app.last.lock().unwrap().values().cloned().collect(), app.prefs.lock().unwrap().global_key.clone());
    let refs: Vec<&api::Status> = all.iter().collect();
    let chosen = bar_box(&app);
    let st = chosen.as_ref().and_then(|b| all.iter().find(|s| s.box_id == b.id));
    let state = bar::disc_for(&refs);
    let (mut brief, mut note) = (None, None);
    match (&chosen, st) {
        (None, _) => note = Some("No box is paired yet. Open the OneMind icon to pair one.".to_string()),
        (Some(_), Some(s)) if !s.reachable => note = Some("Your box is not reachable, so there is no brief.".to_string()),
        (Some(b), _) => {
            let (b, token) = box_and_token(&app, &b.id).map_err(|e| e.to_string())?;
            let http = http_for(&app, &b, false)?;
            match api::get(&http, &b.url, Some(&token), &bar::briefing_path(&zone)).await {
                Ok(Some(v)) => {
                    brief = bar::parse_brief(&v, api::now());
                    if brief.is_none() {
                        note = Some("The box sent an empty brief.".to_string());
                    }
                }
                Ok(None) => note = Some("This box does not write a brief yet.".to_string()),
                Err(_) => note = Some("The box did not answer the brief just now.".to_string()),
            }
        }
    }
    Ok(bar::BarView {
        disc: state,
        word: state.word(),
        reader: state.reader(),
        box_name: st.and_then(|s| s.name.clone()).or_else(|| chosen.as_ref().map(|b| b.name.clone())),
        brief,
        brief_note: note,
        needs: bar::needs_row(refs.iter().map(|s| bar::needs(s)).sum()),
        ai: bar::ai_row(st.and_then(|s| s.agents.as_ref()), st.and_then(|s| s.stopped) == Some(true)),
        pickup: None,
        moments: Vec::new(),
        key,
    })
}

/// Enter in the bar: the hub window opens with the typed words in its run bar. Nothing runs from here.
#[tauri::command]
fn bar_submit(app_handle: AppHandle, query: String) {
    if let Some(w) = app_handle.get_webview_window(bar::LABEL) {
        let _ = w.hide();
    }
    with_hub(&app_handle, bar::submit_script(&query));
}

/// A row of the bar opens its place in the hub window (only the places bar.rs lists).
#[tauri::command]
fn bar_go(app_handle: AppHandle, dest: String) -> Result<(), String> {
    let script = bar::go_script(&dest).ok_or("unknown_place")?;
    if let Some(w) = app_handle.get_webview_window(bar::LABEL) {
        let _ = w.hide();
    }
    with_hub(&app_handle, script);
    Ok(())
}

// ---- the global key (shortcut.rs) ----

#[derive(Serialize)]
struct ShortcutView {
    /// The saved key (`Control+Space`), empty when off.
    key: String,
    /// True when the OS accepted it. False: off, or another app holds it.
    active: bool,
}

fn shortcut_view(app_handle: &AppHandle) -> ShortcutView {
    let key = app_handle.state::<App>().prefs.lock().unwrap().global_key.clone();
    let active = !key.is_empty() && app_handle.global_shortcut().is_registered(key.as_str());
    ShortcutView { key, active }
}

#[tauri::command]
fn shortcut_get(app_handle: AppHandle) -> ShortcutView {
    shortcut_view(&app_handle)
}

/// Change the global key, or turn it off with an empty string. The new key is registered before the old
/// one is released, so a key the OS refuses leaves the old one working.
#[tauri::command]
fn shortcut_set(app_handle: AppHandle, key: String) -> Result<ShortcutView, String> {
    let app = app_handle.state::<App>();
    let want = if key.trim().is_empty() { String::new() } else { shortcut::normalize(&key).ok_or("invalid_shortcut")? };
    let old = app.prefs.lock().unwrap().global_key.clone();
    if want != old {
        let gs = app_handle.global_shortcut();
        if !want.is_empty() {
            gs.register(want.as_str()).map_err(|_| "shortcut_taken".to_string())?;
        }
        if !old.is_empty() {
            let _ = gs.unregister(old.as_str());
        }
        let mut p = app.prefs.lock().unwrap();
        p.global_key = want;
        if let Err(e) = p.save(app.config_dir.clone()) {
            return Err(e);
        }
    }
    Ok(shortcut_view(&app_handle))
}

/// The hub menu's Space 1 to 9: the dashboard's own Option+digit action, run by id so the menu and the
/// key do the same thing (dashboard shell/keys/keymap.ts).
fn go_space(app_handle: &AppHandle, n: u8) {
    if let Some(script) = hub::space_script(n) {
        with_hub(app_handle, script);
    }
}

/// While the hub window is open the app is an ordinary Mac app (Dock icon, Command+Tab, its own menu bar);
/// when it closes the app goes back to the menu bar only. Other systems have no such switch.
#[cfg(target_os = "macos")]
fn hub_presence(app_handle: &AppHandle, open: bool) {
    let _ = app_handle.set_activation_policy(if open { tauri::ActivationPolicy::Regular } else { tauri::ActivationPolicy::Accessory });
}
#[cfg(not(target_os = "macos"))]
fn hub_presence(_: &AppHandle, _: bool) {}
// ---- dictation anywhere (dictation.rs) ----

/// The box dictation talks to: the one shown in the hub, else the first paired box.
fn dictation_box(app_handle: &AppHandle) -> Option<String> {
    let app = app_handle.state::<App>();
    let shown = app.hub_box.lock().unwrap().clone();
    shown.or_else(|| app.store.list().into_iter().next().map(|b| b.id))
}

fn dictation_banner(app_handle: &AppHandle, body: &str) {
    let _ = app_handle.notification().builder().title("OneMind dictation").body(plain(body)).show();
}

/// The global key went down or up. Down starts the microphone, up sends the clip to the box and types the answer.
fn dictation_key(app_handle: &AppHandle, state: ShortcutState) {
    let live = app_handle.state::<dictation::Live>();
    match state {
        ShortcutState::Pressed => {
            let mut held = live.capture.lock().unwrap();
            if held.is_some() {
                return;
            }
            match dictation::start_capture() {
                Ok(c) => *held = Some((c, Instant::now())),
                Err(code) => dictation_banner(app_handle, &dictation::failure_text(&code)),
            }
        }
        ShortcutState::Released => {
            let Some((capture, since)) = live.capture.lock().unwrap().take() else { return };
            let held = since.elapsed();
            let handle = app_handle.clone();
            std::thread::spawn(move || {
                let (samples, rate) = capture.finish();
                if dictation::judge(held) == dictation::Hold::TooShort || samples.is_empty() {
                    return;
                }
                let wav = dictation::wav_16k(&samples, rate);
                tauri::async_runtime::spawn(async move { dictation_finish(handle, wav).await });
            });
        }
    }
}

async fn dictation_finish(app_handle: AppHandle, wav: Vec<u8>) {
    let app = app_handle.state::<App>();
    let Some(id) = dictation_box(&app_handle) else {
        return dictation_banner(&app_handle, &dictation::failure_text("no_box"));
    };
    let sent = async {
        let (b, t) = box_and_token(&app, &id).map_err(|_| "unauthorized".to_string())?;
        let http = http_for(&app, &b, false)?;
        dictation::call(&http, reqwest::Method::POST, &b.url, &t, "/v1/dictation/transcribe", Some(&dictation::clip_body(&wav)))
            .await
            .map_err(|e| dictation::code_of(&e))
    }
    .await;
    let text = match sent {
        Ok(v) => v.get("text").and_then(|t| t.as_str()).unwrap_or("").trim().to_string(),
        Err(code) => return dictation_banner(&app_handle, &dictation::failure_text(&code)),
    };
    if text.is_empty() {
        return dictation_banner(&app_handle, "No speech was heard. Hold the key and try again.");
    }
    if !dictation::accessibility_trusted() {
        // No typing without the system's permission: show the words so nothing is lost.
        return dictation_banner(&app_handle, &format!("{text}\n\nAllow OneMind under Accessibility to type this for you."));
    }
    let _ = app_handle.run_on_main_thread(move || {
        let _ = dictation::type_text(&text);
    });
}

/// (Re)register the global key from the saved settings: nothing is registered while dictation is off.
fn dictation_apply(app_handle: &AppHandle) -> Result<(), String> {
    let gs = app_handle.global_shortcut();
    let _ = gs.unregister_all();
    // The system-wide key (shortcut.rs) shares the plugin: put it back after clearing.
    let global = app_handle.state::<App>().prefs.lock().unwrap().global_key.clone();
    if !global.is_empty() {
        let _ = gs.register(global.as_str());
    }
    let s = app_handle.state::<dictation::Live>().settings.lock().unwrap().clone();
    if s.enabled {
        gs.register(s.shortcut.as_str()).map_err(|_| "shortcut_unavailable".to_string())?;
    }
    Ok(())
}

#[derive(Serialize)]
struct DictationState {
    enabled: bool,
    shortcut: String,
    accessibility: bool,
    /// macOS only: the pane to open, so the person can allow typing into other apps.
    can_open_accessibility: bool,
    /// The box's own answer (`GET /v1/dictation`), or why there is none.
    box_status: Option<serde_json::Value>,
    box_error: Option<String>,
}

/// What the Dictation card shows: this Mac's settings and permission, and the box's real engine and models.
#[tauri::command]
async fn dictation_state(app_handle: AppHandle) -> DictationState {
    let s = app_handle.state::<dictation::Live>().settings.lock().unwrap().clone();
    let app = app_handle.state::<App>();
    let (box_status, box_error) = match dictation_box(&app_handle) {
        None => (None, Some("no_box".to_string())),
        Some(id) => match box_and_token(&app, &id).and_then(|(b, t)| http_for(&app, &b, false).map(|h| (h, b, t))) {
            Err(_) => (None, Some("unauthorized".to_string())),
            Ok((h, b, t)) => match dictation::call(&h, reqwest::Method::GET, &b.url, &t, "/v1/dictation", None).await {
                Ok(v) => (Some(v), None),
                Err(e) => (None, Some(dictation::code_of(&e))),
            },
        },
    };
    DictationState {
        enabled: s.enabled,
        shortcut: s.shortcut,
        accessibility: dictation::accessibility_trusted(),
        can_open_accessibility: cfg!(target_os = "macos"),
        box_status,
        box_error,
    }
}

#[tauri::command]
fn dictation_set(app_handle: AppHandle, enabled: bool, shortcut: String) -> Result<(), String> {
    if !dictation::valid_shortcut(&shortcut) {
        return Err("shortcut_invalid".into());
    }
    let live = app_handle.state::<dictation::Live>();
    let next = dictation::Settings { enabled, shortcut };
    let previous = std::mem::replace(&mut *live.settings.lock().unwrap(), next.clone());
    if let Err(e) = dictation_apply(&app_handle) {
        // The key is taken by another app: keep what worked before.
        *live.settings.lock().unwrap() = previous;
        let _ = dictation_apply(&app_handle);
        return Err(e);
    }
    let dir = app_handle.path().app_data_dir().map_err(|_| "config_write_failed".to_string())?;
    dictation::save(&dir, &next)
}

/// Opens the System Settings pane where the person allows OneMind to type into other apps (macOS).
#[tauri::command]
fn dictation_open_accessibility(app_handle: AppHandle) -> Result<(), String> {
    if !cfg!(target_os = "macos") {
        return Err("not_needed".into());
    }
    app_handle.opener().open_url(dictation::ACCESSIBILITY_PANE, None::<&str>).map_err(|_| "open_failed".to_string())
}

/// Owner: choose which installed model the box's speech engine uses.
#[tauri::command]
async fn dictation_model(app_handle: AppHandle, id: String) -> Result<(), String> {
    let app = app_handle.state::<App>();
    let bx = dictation_box(&app_handle).ok_or("no_box")?;
    let (b, t) = box_and_token(&app, &bx)?;
    let http = http_for(&app, &b, false)?;
    dictation::call(&http, reqwest::Method::PUT, &b.url, &t, "/v1/dictation/model", Some(&json!({ "id": id })))
        .await
        .map(|_| ())
        .map_err(|e| dictation::code_of(&e))
}

/// Opens a link that came from the box (an inbox item), only if it stays on the box's origin.
#[tauri::command]
fn open_link(app_handle: AppHandle, app: State<'_, App>, id: String, link: String) -> Result<(), String> {
    let b = current(&app, &app.store.get(&id).ok_or("unknown_box")?);
    let url = address::box_link(&b.url, &link).ok_or("link_refused")?;
    app_handle.opener().open_url(url, None::<&str>).map_err(|_| "open_failed".to_string())
}

/// Opens the box's approvals page in the browser, where a passkey approval is finished.
#[tauri::command]
fn open_approvals(app_handle: AppHandle, app: State<'_, App>, id: String) -> Result<(), String> {
    open_link(app_handle, app, id, approvals::BROWSER_PATH.into())
}

/// One pending action with its plan, for the approval card.
#[tauri::command]
async fn approval(app: State<'_, App>, id: String, action_id: String) -> Result<approvals::Detail, String> {
    if !api::safe_id(&action_id) {
        return Err("invalid_id".into());
    }
    let (b, t) = box_and_token(&app, &id)?;
    let me = me_of(&app, &id);
    approvals::detail(&http_for(&app, &b, false)?, &b.url, &t, &b.id, &action_id, me.as_ref()).await.map_err(|e| e.code())
}

/// Approve or deny. `plan_sha256` is the hash the card showed; approvals.rs checks it again.
#[tauri::command]
#[allow(clippy::too_many_arguments)]
async fn decide(
    app_handle: AppHandle,
    app: State<'_, App>,
    id: String,
    action_id: String,
    decision: String,
    plan_sha256: Option<String>,
    reason: Option<String>,
) -> Result<approvals::Outcome, String> {
    if !api::safe_id(&action_id) {
        return Err("invalid_id".into());
    }
    let (b, t) = box_and_token(&app, &id)?;
    let me = me_of(&app, &id);
    // Approving is a deeper action: a fresh Touch ID check, here in Rust, before anything goes to the box. Denying never asks.
    if biometric::needs_check(&decision) {
        let reason = format!("Approve request {action_id} on {}", b.name);
        biometric::confirm(reason, app.deep.get().allow_password).await.map_err(|r| r.code().to_string())?;
    }
    let out = approvals::decide(&http_for(&app, &b, false)?, &b.url, &t, &action_id, &decision, plan_sha256.as_deref(), reason.as_deref(), me.as_ref())
        .await
        .map_err(|e| e.code())?;
    refresh_one(&app_handle, &b).await;
    Ok(out)
}

/// The owner's choice about the Mac password standing in for Touch ID, and whether this build can ask Touch ID at all.
#[derive(Serialize)]
struct DeepState {
    allow_password: bool,
    touch_id: bool,
}

#[tauri::command]
fn deep_get(app: State<'_, App>) -> DeepState {
    DeepState { allow_password: app.deep.get().allow_password, touch_id: cfg!(target_os = "macos") }
}

/// Turning the password on weakens the check, so it needs a fresh Touch ID (or password) check first.
#[tauri::command]
async fn deep_set(app: State<'_, App>, allow_password: bool) -> Result<DeepState, String> {
    let now = app.deep.get().allow_password;
    if allow_password != now {
        let reason = if allow_password { "Allow your Mac password for deeper actions" } else { "Require Touch ID for deeper actions" };
        // Whichever way it goes, the check uses the current setting; changing it to stricter never needs the weaker path.
        biometric::confirm(reason.to_string(), true).await.map_err(|r| r.code().to_string())?;
        app.deep.set(biometric::DeepPrefs { allow_password })?;
    }
    Ok(DeepState { allow_password: app.deep.get().allow_password, touch_id: cfg!(target_os = "macos") })
}

/// The newest inbox items, read and unread. `None`: this box has no inbox, or the token is
/// not a person's (only people have one).
#[tauri::command]
async fn inbox(app: State<'_, App>, id: String) -> Result<Option<Vec<inbox::Item>>, String> {
    let (b, t) = box_and_token(&app, &id)?;
    match api::get(&http_for(&app, &b, false)?, &b.url, Some(&t), inbox::LIST_PATH).await {
        Ok(Some(v)) => Ok(Some(inbox::parse(&v))),
        Ok(None) | Err(api::ApiError::Unauthorized) => Ok(None),
        Err(e) => Err(e.code()),
    }
}

/// Mark one inbox item read, or all of them when `item_id` is absent.
#[tauri::command]
async fn inbox_read(app_handle: AppHandle, app: State<'_, App>, id: String, item_id: Option<String>) -> Result<(), String> {
    let (b, t) = box_and_token(&app, &id)?;
    let path = match item_id {
        Some(n) if api::safe_id(&n) => format!("/v1/notifications/{n}/read"),
        Some(_) => return Err("invalid_id".into()),
        None => "/v1/notifications/read-all".into(),
    };
    api::post(&http_for(&app, &b, false)?, &b.url, &t, &path, &json!({})).await.map_err(|e| e.code())?;
    refresh_one(&app_handle, &b).await;
    Ok(())
}

/// Open in Finder / Explorer / Files (files.rs, #722; H3): on a Mac Finder mounts the person's own Samba
/// share (so it shows in the sidebar under Locations while mounted), falling back to the WebDAV door when
/// the box has no active home share; a Linux file manager opens davs://, Windows opens the SMB share.
#[tauri::command]
async fn open_files(app_handle: AppHandle, id: String) -> Result<(), String> {
    open_files_for(&app_handle, &id).await
}

async fn open_files_for(app_handle: &AppHandle, id: &str) -> Result<(), String> {
    let app = app_handle.state::<App>();
    let b = current(&app, &app.store.get(id).ok_or("unknown_box")?); // the path in use now (H3 + mesh paths)
    if route_of(&app, id).is_away_dial() {
        return Err("away_files_home_or_mesh".into()); // file sharing is offered on the home network and the mesh only
    }
    let os = std::env::consts::OS;
    let mut target = files::target(os, &b.url).ok_or("invalid_address")?;
    if os == "macos" {
        // The share list needs the sign-in; any failure keeps the WebDAV door rather than blocking Files.
        if let (Ok((_, t)), Ok(http)) = (box_and_token(&app, id), http_for(&app, &b, false)) {
            if let Ok(Some(v)) = api::get(&http, &b.url, Some(&t), files::SHARES_PATH).await {
                let me = me_of(&app, id).and_then(|m| m.id);
                if let Some(smb) = files::home_share(&v, me.as_deref()).and_then(|n| files::smb_url(&b.url, &n)) {
                    target = files::Target::Mount(smb);
                }
            }
        }
    }
    match target {
        files::Target::Mount(url) => {
            let script = files::mount_script(&url).ok_or("invalid_address")?;
            std::process::Command::new("/usr/bin/osascript").args(["-e", &script]).spawn().map(|_| ()).map_err(|_| "open_failed".to_string())
        }
        files::Target::Url(url) => app_handle.opener().open_url(url, None::<&str>).map_err(|_| "open_failed".to_string()),
        files::Target::Path(path) => app_handle.opener().open_path(path, None::<&str>).map_err(|_| "open_failed".to_string()),
    }
}

// ---- joining this computer to the box's own mesh (meshjoin.rs) ----

/// The box's own reason word when it gives one (`mesh_off`, `mesh_key_gone`, ...), else the error code.
fn mesh_err(e: api::ApiError) -> String {
    match &e {
        api::ApiError::Refused { reason: Some(r), .. } if r.starts_with("mesh_") => r.clone(),
        _ => e.code(),
    }
}

/// This person's mesh devices and approved keys on the box, and whether the Tailscale client is here.
#[tauri::command]
async fn mesh_info(app: State<'_, App>, id: String) -> Result<meshjoin::MeshInfo, String> {
    let (b, t) = box_and_token(&app, &id)?;
    let http = http_for(&app, &b, false)?;
    match api::get(&http, &b.url, Some(&t), meshjoin::DEVICES_PATH).await.map_err(|e| e.code())? {
        Some(v) => {
            let mut m = meshjoin::parse_devices(&v, meshjoin::find_client().is_some());
            m.builtin = meshd::binary().is_some();
            Ok(m)
        }
        None => Err("mesh_not_offered".into()),
    }
}

/// Step 1: hand the box's CA to the system so the Tailscale client trusts the box's Headscale. On a
/// Mac it is the box's trust profile, downloaded over the pinned connection; elsewhere the pinned CA
/// itself. The file is only opened: the person installs it, the app never does.
#[tauri::command]
async fn mesh_trust(app_handle: AppHandle, app: State<'_, App>, id: String) -> Result<(), String> {
    let b = current(&app, &app.store.get(&id).ok_or("unknown_box")?);
    let der = join::from_hex(b.ca_der.as_deref().ok_or("hub_needs_join")?).ok_or("ca_invalid")?;
    let (name, body) = if cfg!(target_os = "macos") {
        let http = http_for(&app, &b, false)?;
        let resp = http.get(format!("{}{}", b.url, meshjoin::TRUST_PROFILE_PATH)).send().await.map_err(|_| "unreachable".to_string())?;
        let body = if resp.status().is_success() { resp.bytes().await.map_err(|_| "unreachable".to_string())? } else { Default::default() };
        if body.is_empty() || body.len() > 64 * 1024 {
            return Err("mesh_trust_unavailable".into());
        }
        ("OneMind-box-trust.mobileconfig", body.to_vec())
    } else {
        ("OneMind-box-ca.crt", der)
    };
    let dir = app_handle.path().download_dir().or_else(|_| app_handle.path().app_cache_dir()).map_err(|_| "open_failed".to_string())?;
    let file = dir.join(name);
    std::fs::write(&file, body).map_err(|_| "open_failed".to_string())?;
    app_handle.opener().open_path(file.to_string_lossy(), None::<&str>).map_err(|_| "open_failed".to_string())
}

/// Step 2: ask the box to add this computer to the mesh (`mesh.device.add`). An owner approves it.
#[tauri::command]
async fn mesh_request(app_handle: AppHandle, app: State<'_, App>, id: String, label: String) -> Result<String, String> {
    let label = label.trim().to_string();
    if !meshjoin::label_ok(&label) {
        return Err("mesh_label_invalid".into());
    }
    let (b, t) = box_and_token(&app, &id)?;
    let body = json!({ "label": label, "method": "auth_key", "idempotency_key": format!("desktop-mesh:{}:{}", api::now(), std::process::id()) });
    let v = api::post(&http_for(&app, &b, false)?, &b.url, &t, meshjoin::DEVICES_PATH, &body).await.map_err(mesh_err)?;
    let saved = app.store.get(&id).ok_or("unknown_box")?;
    refresh_one(&app_handle, &saved).await;
    Ok(api::s(&v, "id").unwrap_or_default())
}

/// Steps 3 and 4: collect the approved key once and join the box's Headscale with it. With the built-in
/// client (meshd.rs) in this build, the key goes to it (start_meshd); otherwise only with the Tailscale
/// client present, which is signed in with it (meshjoin::sign_in). The key never reaches the web view.
#[tauri::command]
async fn mesh_connect(app_handle: AppHandle, app: State<'_, App>, id: String, action_id: String) -> Result<(), String> {
    if !api::safe_id(&action_id) {
        return Err("invalid_id".into());
    }
    if meshd::binary().is_some() {
        let (b, t) = box_and_token(&app, &id)?;
        if b.ca_der.is_none() {
            return Err("hub_needs_join".into());
        }
        let v = api::post(&http_for(&app, &b, false)?, &b.url, &t, meshjoin::KEY_PATH, &json!({ "action_id": action_id })).await.map_err(mesh_err)?;
        let (control, key) = (api::s(&v, "control_url").unwrap_or_default(), api::s(&v, "auth_key").unwrap_or_default());
        if !meshjoin::control_ok(&control) {
            return Err("mesh_control_refused".into());
        }
        if !meshjoin::key_ok(&key) {
            return Err("mesh_key_refused".into());
        }
        let mut saved = app.store.get(&id).ok_or("unknown_box")?;
        saved.mesh_control = Some(control.trim_end_matches('/').to_string());
        saved.mesh_label = api::s(&v, "label").filter(|l| meshjoin::label_ok(l));
        saved.meshd_on = true;
        only_meshd_box(&app, &id)?;
        app.store.upsert(saved.clone())?;
        return start_meshd(&app_handle, &app, &saved, Some(&key));
    }
    let client = meshjoin::find_client().ok_or("mesh_client_missing")?;
    let dir = app_handle.path().app_cache_dir().map_err(|_| "mesh_key_file".to_string())?;
    let (b, t) = box_and_token(&app, &id)?;
    let v = api::post(&http_for(&app, &b, false)?, &b.url, &t, meshjoin::KEY_PATH, &json!({ "action_id": action_id })).await.map_err(mesh_err)?;
    let (control, key) = (api::s(&v, "control_url").unwrap_or_default(), api::s(&v, "auth_key").unwrap_or_default());
    meshjoin::sign_in(&client, &dir, &control, &key).await
}

// ---- the built-in mesh client (meshd.rs) ----

/// Start the sidecar for a box that joined the mesh with it. `key`: the one-time key, only right after
/// collecting it; later starts use the node's saved state. The key goes into a file only this user can
/// read, which the sidecar deletes once it has read it (and the app deletes if the start fails).
fn start_meshd(app_handle: &AppHandle, app: &App, b: &store::SavedBox, key: Option<&str>) -> Result<(), String> {
    let bin = meshd::binary().ok_or("meshd_not_bundled")?;
    let control = b.mesh_control.as_deref().ok_or("meshd_not_joined")?;
    let der = join::from_hex(b.ca_der.as_deref().ok_or("hub_needs_join")?).ok_or("ca_invalid")?;
    let dir = meshd::state_dir(&app.data_dir, &b.id);
    std::fs::create_dir_all(&dir).map_err(|_| "mesh_state_dir".to_string())?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(&dir, std::fs::Permissions::from_mode(0o700));
    }
    let ca = dir.join("box-ca.pem");
    std::fs::write(&ca, meshd::ca_pem(&der)).map_err(|_| "mesh_state_dir".to_string())?;
    let key_file = match key {
        Some(k) => {
            let f = dir.join("join-key");
            meshjoin::write_private(&f, k).map_err(|_| "mesh_key_file".to_string())?;
            Some(f)
        }
        None => None,
    };
    let started = meshd::args(control, &dir, key_file.as_deref(), Some(&ca), b.mesh_label.as_deref().unwrap_or("onemind-desktop"))
        .map(|mut a| {
            // Away from home through the owner's relay: the sidecar reaches the box's Headscale there, pinned to the box CA.
            if let Some(relay) = meshd::control_via(control, b.relay_url.as_deref()) {
                a.extend(["--control-via".to_string(), relay]);
            }
            a
        })
        .map_err(str::to_string)
        .and_then(|args| {
            let handle = app_handle.clone();
            app.meshd.start(&bin, &args, &b.id, Arc::new(move |s: meshd::Status| {
                let _ = handle.emit("meshd", &s);
            }))
        });
    if started.is_err() {
        if let Some(f) = key_file {
            let _ = std::fs::remove_file(f);
        }
    }
    started
}

/// One box at a time: switching the built-in client on for one box switches it off for the others.
fn only_meshd_box(app: &App, id: &str) -> Result<(), String> {
    for mut other in app.store.list().into_iter().filter(|b| b.id != id && b.meshd_on) {
        other.meshd_on = false;
        app.via_meshd.lock().unwrap().remove(&other.id);
        app.store.upsert(other)?;
    }
    Ok(())
}

/// What the Settings row shows (real state only; `off` until the sidecar runs).
#[tauri::command]
fn meshd_status(app: State<'_, App>) -> meshd::Status {
    app.meshd.status()
}

/// The Settings switch. On: start the built-in client for a box that joined the mesh with it. Off: stop it.
#[tauri::command]
async fn meshd_set(app_handle: AppHandle, app: State<'_, App>, id: String, on: bool) -> Result<meshd::Status, String> {
    let mut b = app.store.get(&id).ok_or("unknown_box")?;
    if on {
        only_meshd_box(&app, &id)?;
        start_meshd(&app_handle, &app, &b, None)?;
    } else {
        app.meshd.stop_for(&id);
        app.via_meshd.lock().unwrap().remove(&id);
    }
    b.meshd_on = on;
    app.store.upsert(b)?;
    Ok(app.meshd.status())
}

// ---- box management (manage.rs): every write only FILES a request; an owner approves it ----

/// A refusal reason the UI explains on its own (the box's `plan_changed`), else the error code.
fn manage_err(e: api::ApiError) -> String {
    match &e {
        api::ApiError::Refused { reason: Some(r), .. } if r == "plan_changed" => "plan_changed".into(),
        _ => e.code(),
    }
}

/// Installed apps with the lifecycle actions each offers.
#[tauri::command]
async fn manage_apps(app: State<'_, App>, id: String) -> Result<Vec<manage::AppRow>, String> {
    let (b, t) = box_and_token(&app, &id)?;
    match api::get(&http_for(&app, &b, false)?, &b.url, Some(&t), "/v1/apps").await {
        Ok(Some(v)) => Ok(manage::parse_apps(&v)),
        Ok(None) => Ok(Vec::new()),
        Err(e) => Err(manage_err(e)),
    }
}

/// The plan an app action would run. Files nothing.
#[tauri::command]
async fn manage_plan(app: State<'_, App>, id: String, app_id: String, kind: String) -> Result<manage::PlanView, String> {
    let (b, t) = box_and_token(&app, &id)?;
    manage::preview(&http_for(&app, &b, false)?, &b.url, &t, &app_id, &kind).await.map_err(manage_err)
}

/// File the request, bound to the plan hash the card showed. It then waits for an owner.
#[tauri::command]
async fn manage_request(app_handle: AppHandle, app: State<'_, App>, id: String, app_id: String, kind: String, plan_sha256: String) -> Result<manage::Filed, String> {
    let (b, t) = box_and_token(&app, &id)?;
    let out = manage::request_lifecycle(&http_for(&app, &b, false)?, &b.url, &t, &app_id, &kind, &plan_sha256).await.map_err(manage_err)?;
    refresh_one(&app_handle, &b).await;
    Ok(out)
}

/// Backup status, destinations and the last runs. `None`: this box has no backup service yet.
#[tauri::command]
async fn manage_backups(app: State<'_, App>, id: String) -> Result<Option<manage::BackupView>, String> {
    let (b, t) = box_and_token(&app, &id)?;
    manage::backups(&http_for(&app, &b, false)?, &b.url, &t).await.map_err(manage_err)
}

/// File a backup run or a backup check (`run` or `verify`). Restore is not offered here.
#[tauri::command]
async fn manage_backup_request(app_handle: AppHandle, app: State<'_, App>, id: String, kind: String) -> Result<manage::Filed, String> {
    let (b, t) = box_and_token(&app, &id)?;
    let out = manage::request_backup(&http_for(&app, &b, false)?, &b.url, &t, &kind).await.map_err(manage_err)?;
    refresh_one(&app_handle, &b).await;
    Ok(out)
}

/// First-run preferences (owner only; anyone else gets `permission_denied`).
#[tauri::command]
async fn manage_settings(app: State<'_, App>, id: String) -> Result<Option<manage::Settings>, String> {
    let (b, t) = box_and_token(&app, &id)?;
    manage::settings(&http_for(&app, &b, false)?, &b.url, &t).await.map_err(manage_err)
}

#[tauri::command]
async fn manage_settings_save(app_handle: AppHandle, app: State<'_, App>, id: String, body: manage::SettingsBody) -> Result<manage::Settings, String> {
    let (b, t) = box_and_token(&app, &id)?;
    let out = manage::save_settings(&http_for(&app, &b, false)?, &b.url, &t, &body).await.map_err(manage_err)?;
    refresh_one(&app_handle, &b).await;
    Ok(out)
}

// ---- the popover's top bar: mode, Stop, search (controls.rs) ----

/// Choose the hub's desktop mode (owner only; the box refuses anyone else). Omni needs a passkey, so it
/// is not accepted here.
#[tauri::command]
async fn set_mode(app_handle: AppHandle, app: State<'_, App>, id: String, mode: String) -> Result<(), String> {
    if !controls::mode_settable(&mode) {
        return Err("invalid_mode".into());
    }
    let (b, t) = box_and_token(&app, &id)?;
    api::put(&http_for(&app, &b, false)?, &b.url, &t, controls::MODE_PATH, &json!({ "mode": mode })).await.map_err(|e| e.code())?;
    refresh_one(&app_handle, &b).await;
    Ok(())
}

/// Apply a software Stop (pause, scoped, timed). It only removes power, so it needs no passkey, but the
/// popover always asks first. Resuming is the owner's passkey step on the box, never done here.
#[tauri::command]
async fn stop_apply(app_handle: AppHandle, app: State<'_, App>, id: String, scope: String, duration: String) -> Result<(), String> {
    let body = controls::stop_body(&scope, &duration).map_err(str::to_string)?;
    let (b, t) = box_and_token(&app, &id)?;
    let nonce = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_nanos() as u64).unwrap_or(0);
    api::post_keyed(&http_for(&app, &b, false)?, &b.url, &t, controls::STOP_PATH, &body, &controls::idempotency_key(nonce))
        .await
        .map_err(|e| e.code())?;
    refresh_one(&app_handle, &b).await;
    Ok(())
}

/// Search the box (`GET /v1/search`): the hits the person may open, as deep links.
#[tauri::command]
async fn search_box(app: State<'_, App>, id: String, q: String) -> Result<Vec<controls::Hit>, String> {
    let path = controls::search_path(&q).ok_or("invalid_query")?;
    let (b, t) = box_and_token(&app, &id)?;
    match api::get(&http_for(&app, &b, false)?, &b.url, Some(&t), &path).await {
        Ok(Some(v)) => Ok(controls::parse_hits(&v)),
        Ok(None) => Ok(Vec::new()),
        Err(e) => Err(e.code()),
    }
}

// ---- launch at login (opt-in, off until the person turns it on) ----

/// Is OneMind set to start when this person logs in? An error reads as "no".
// ---- app updates from the owner's box (updates.rs) ----

/// The box the app updates from: the first box joined by its link or code (the owner's own box, with a
/// pinned CA) that has a token, over the path in use now. A box paired with a pasted token has no pin
/// and is never an update source.
fn update_source(app_handle: &AppHandle) -> Option<updates::Source> {
    let app = app_handle.state::<App>();
    app.store.list().into_iter().find_map(|saved| {
        let b = current(&app, &saved);
        let ca_der = join::from_hex(b.ca_der.as_deref()?)?;
        let token = store::token(&b.id)?;
        let name = app.last.lock().unwrap().get(&b.id).and_then(|s| s.name.clone()).unwrap_or_else(|| b.name.clone());
        Some(updates::Source { name, base: b.url.clone(), ca_der, dial: b.dial.clone(), token })
    })
}

#[tauri::command]
async fn update_check(app_handle: AppHandle, pending: State<'_, updates::Pending>) -> Result<updates::Check, String> {
    updates::check(&app_handle, &pending, update_source(&app_handle)).await
}

#[tauri::command]
async fn update_install(app_handle: AppHandle, pending: State<'_, updates::Pending>) -> Result<(), String> {
    updates::install(&app_handle, &pending).await
}

#[tauri::command]
fn autostart_get(app_handle: AppHandle) -> bool {
    app_handle.autolaunch().is_enabled().unwrap_or(false)
}

#[tauri::command]
fn autostart_set(app_handle: AppHandle, on: bool) -> Result<bool, String> {
    let l = app_handle.autolaunch();
    if on { l.enable() } else { l.disable() }.map_err(|_| "autostart_failed".to_string())?;
    Ok(l.is_enabled().unwrap_or(on))
}

#[tauri::command]
fn hide(window: WebviewWindow) {
    let _ = window.hide();
}

#[tauri::command]
fn quit(app_handle: AppHandle) {
    app_handle.exit(0);
}

// ---- polling, events, notifications, tray ----

async fn refresh_one(app_handle: &AppHandle, b: &store::SavedBox) {
    let app = app_handle.state::<App>();
    let gate = app.refreshing.lock().unwrap().entry(b.id.clone()).or_default().clone();
    let _turn = gate.lock().await;
    let routed_box = routed(&app, b).await;
    let b = &routed_box;
    let st = match http_for(&app, b, false) {
        Err(e) => api::Status { error: Some(e), ..api::Status::unasked(&b.id) },
        Ok(http) => match store::token(&b.id) {
            Some(t) => {
                let st = api::status(&http, &b.id, &b.url, &t).await;
                let (st, t) = match renew(&app, b, &http, &st, &t).await {
                    Some(fresh) => (api::status(&http, &b.id, &b.url, &fresh).await, fresh),
                    None => (st, t),
                };
                if st.reachable && b.ca_der.is_some() {
                    learn_away(&app, b, &http, &t).await;
                }
                st
            }
            None => {
                let mut s = api::status(&http, &b.id, &b.url, "").await;
                s.error = Some("token_missing".into());
                s
            }
        },
    };
    let mut st = st;
    if !st.reachable && st.error.as_deref() == Some("unreachable") && app.store.get(&b.id).is_some_and(|s| s.meshd_on) {
        // Not reachable directly, and the built-in mesh could not stand in: say why (meshd::decide).
        if let meshd::Reach::Unreachable(code) = meshd::decide(false, &app.meshd.status(), app.meshd.proxy_for(&b.id).as_ref(), &b.id) {
            st.error = Some(code.into());
        }
    }
    notify_new(app_handle, b, &st);
    app.last.lock().unwrap().insert(b.id.clone(), st.clone());
    let _ = app_handle.emit("status", &st);
    update_tray(app_handle);
}

/// A joined box's access token lives minutes; when the box refuses it, trade the refresh token
/// for a new pair (once) and keep both in the keychain. Returns the new access token.
async fn renew(app: &App, b: &store::SavedBox, http: &reqwest::Client, st: &api::Status, stale: &str) -> Option<String> {
    if st.error.as_deref() != Some("unauthorized") || b.ca_der.is_none() {
        return None;
    }
    renew_token(app, b, http, Some(stale)).await
}

/// One renewal at a time per app: a refresh token works once, so the popover's poll and the hub window
/// must not both spend it. A caller that waited finds the new token already in the keychain and uses it.
async fn renew_token(app: &App, b: &store::SavedBox, http: &reqwest::Client, stale: Option<&str>) -> Option<String> {
    let _one = app.renewing.lock().await;
    if let Some(now) = store::token(&b.id).filter(|t| Some(t.as_str()) != stale) {
        return Some(now);
    }
    let t = join::refresh(http, &b.url, &store::refresh_token(&b.id)?).await.ok()?;
    store::save_token(&b.id, &t.access_token).ok()?;
    store::save_refresh(&b.id, &t.refresh_token).ok()?;
    Some(t.access_token)
}

fn notify_new(app_handle: &AppHandle, b: &store::SavedBox, st: &api::Status) {
    // An unreachable box reports nothing; keep what was announced until it answers again.
    if !st.reachable {
        return;
    }
    let app = app_handle.state::<App>();
    let quiet_backlog = (st.inbox.is_some() || st.alerts.is_some()) && app.inbox_primed.lock().unwrap().insert(b.id.clone());
    let name = st.name.as_deref().unwrap_or(&b.name);
    let banners = {
        let mut seen = app.notified.lock().unwrap();
        inbox::banners(&b.id, name, &st.pending, st.inbox.as_deref(), st.alerts.as_deref(), &mut seen, quiet_backlog)
    };
    for x in banners {
        // `open` and `box` ride along so a click on the banner opens the item (route_link). The banner has
        // no buttons and a click only shows the item; nothing is approved by it.
        let _ = app_handle.notification().builder().title(plain(&x.title)).body(plain(&x.body)).extra("open", x.open).extra("box", &b.id).show();
    }
}

/// Banner text from the box stays text. Linux notification servers may render a subset of HTML
/// in the body (freedesktop `body-markup`), so markup characters are escaped there.
fn plain(s: &str) -> String {
    if cfg!(target_os = "linux") {
        s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
    } else {
        s.to_string()
    }
}

fn update_tray(app_handle: &AppHandle) {
    let app = app_handle.state::<App>();
    let last = app.last.lock().unwrap();
    let pending: usize = last.values().map(|s| s.pending.len()).sum();
    let down = last.values().filter(|s| !s.reachable).count();
    let alerts: usize = last.values().map(|s| s.alerts.as_ref().map_or(0, |a| a.iter().filter(|x| x.state == "open").count())).sum();
    let needs = pending + alerts;
    if let Some(item) = app_handle.try_state::<NeedsItem>() {
        let _ = item.0.set_text(if needs == 0 { "Nothing needs you".to_string() } else { format!("Needs you: {needs}") });
    }
    if let Some(item) = app_handle.try_state::<StateItem>() {
        let first = app.store.list().into_iter().next();
        let st = first.as_ref().and_then(|b| last.get(&b.id));
        let name = first.as_ref().map(|b| st.and_then(|s| s.name.clone()).unwrap_or_else(|| b.name.clone()));
        let _ = item.0.set_text(files::state_line(name.as_deref(), st.map(|s| s.reachable)));
    }
    if let Some(tray) = app_handle.tray_by_id("main") {
        // The disc (disc.rs): drawn for the state the boxes report. Before the first poll, or with no box
        // paired, it stays a plain ring: nothing is claimed that is not known.
        let all: Vec<&api::Status> = last.values().collect();
        let known = !all.is_empty();
        let state = if known { bar::disc_for(&all) } else { disc::Disc::Calm };
        let tip = if !known {
            if app.store.list().is_empty() { "OneMind: no box paired yet".to_string() } else { "OneMind".to_string() }
        } else {
            bar::tooltip(state, bar::needs_all(&all), down)
        };
        let _ = tray.set_tooltip(Some(&tip));
        if let Some(mem) = app_handle.try_state::<TrayDisc>() {
            let mut shown = mem.0.lock().unwrap();
            if *shown != Some(state) {
                let template = cfg!(target_os = "macos");
                let img = tauri::image::Image::new_owned(disc::icon_rgba(state, template), disc::SIZE, disc::SIZE);
                if tray.set_icon(Some(img)).is_ok() {
                    let _ = tray.set_icon_as_template(template);
                    *shown = Some(state);
                }
            }
        }
        // No number beside the icon: the disc shows what kind of moment it is, never how many (the count
        // is in the menu's first line and in the popover).
        #[cfg(target_os = "macos")]
        let _ = tray.set_title(None::<String>);
    }
}

fn set_live(app_handle: &AppHandle, box_id: &str, on: bool) {
    let app = app_handle.state::<App>();
    let changed = {
        let mut live = app.live.lock().unwrap();
        if on { live.insert(box_id.to_string()) } else { live.remove(box_id) }
    };
    if changed {
        let _ = app_handle.emit("live", json!({ "box_id": box_id, "live": on }));
    }
}

/// Follow one box's event stream for as long as the box is saved. Events only wake a REST
/// refresh (events.rs); the stream reconnects with `Last-Event-ID` and backs off on errors.
async fn follow(app_handle: AppHandle, box_id: String) {
    let mut last_id: Option<String> = None;
    let mut backoff = events::MIN_WAIT;
    loop {
        let Some(saved) = app_handle.state::<App>().store.get(&box_id) else { return };
        let b = current(&app_handle.state::<App>(), &saved);
        let client = http_for(&app_handle.state::<App>(), &b, true);
        let status = match (store::token(&b.id), client) {
            (_, Err(_)) => None,
            (None, _) => Some(401),
            (Some(token), Ok(client)) => {
                let mut req = client
                    .get(format!("{}{}", b.url, events::PATH))
                    .bearer_auth(&token)
                    .header("accept", "text/event-stream");
                if let Some(id) = &last_id {
                    req = req.header("last-event-id", id.as_str());
                }
                match req.send().await {
                    Err(_) => None,
                    Ok(mut resp) => {
                        let code = resp.status().as_u16();
                        if code == 200 {
                            set_live(&app_handle, &box_id, true);
                            backoff = events::MIN_WAIT;
                            let mut parser = events::Parser::default();
                            let mut last_wake: Option<Instant> = None;
                            while let Ok(Some(chunk)) = resp.chunk().await {
                                let Ok(evs) = parser.push(&chunk) else { break };
                                if let Some(id) = parser.last_id() {
                                    last_id = Some(id.to_string());
                                }
                                let due = last_wake.is_none_or(|t| t.elapsed() >= WAKE_GAP);
                                if due && evs.iter().any(|e| events::wakes(&e.kind)) {
                                    last_wake = Some(Instant::now());
                                    refresh_one(&app_handle, &b).await;
                                }
                            }
                            set_live(&app_handle, &box_id, false);
                        }
                        Some(code)
                    }
                }
            }
        };
        let wait = events::wait_after(status, backoff);
        backoff = (backoff * 2).min(events::MAX_BACKOFF);
        tokio::time::sleep(Duration::from_secs(wait)).await;
    }
}

/// One follower per saved box; followers of removed boxes stop.
fn ensure_followers(app_handle: &AppHandle) {
    let app = app_handle.state::<App>();
    let ids: HashSet<String> = app.store.list().into_iter().map(|b| b.id).collect();
    let mut stopped = Vec::new();
    {
        let mut f = app.followers.lock().unwrap();
        f.retain(|id, h| {
            let keep = ids.contains(id);
            if !keep {
                h.abort();
                stopped.push(id.clone());
            }
            keep
        });
        for id in ids {
            if !f.contains_key(&id) {
                let h = tauri::async_runtime::spawn(follow(app_handle.clone(), id.clone()));
                f.insert(id, h);
            }
        }
    }
    for id in stopped {
        set_live(app_handle, &id, false);
    }
}

fn spawn_poller(app_handle: AppHandle) {
    tauri::async_runtime::spawn(async move {
        loop {
            ensure_followers(&app_handle);
            let boxes = app_handle.state::<App>().store.list();
            for b in boxes {
                refresh_one(&app_handle, &b).await;
            }
            tokio::time::sleep(POLL).await;
        }
    });
}

/// Show the popover under the menu-bar icon (macOS) or above the tray icon (Windows).
fn toggle_popover(app_handle: &AppHandle, anchor: Option<Rect>) {
    let Some(w) = app_handle.get_webview_window("main") else { return };
    if w.is_visible().unwrap_or(false) {
        let _ = w.hide();
        return;
    }
    if let (Some(r), Ok(size)) = (anchor, w.outer_size()) {
        let scale = w.scale_factor().unwrap_or(1.0);
        let p = r.position.to_physical::<f64>(scale);
        let s = r.size.to_physical::<f64>(scale);
        let monitor = app_handle.monitor_from_point(p.x, p.y).ok().flatten();
        let (mx, my, mw, mh) = monitor
            .map(|m| (m.position().x as f64, m.position().y as f64, m.size().width as f64, m.size().height as f64))
            .unwrap_or((0.0, 0.0, 1e5, 1e5));
        let mut x = p.x + s.width / 2.0 - size.width as f64 / 2.0;
        x = x.clamp(mx + 8.0, mx + mw - size.width as f64 - 8.0);
        let top_half = p.y < my + mh / 2.0;
        let y = if top_half { p.y + s.height + 6.0 } else { p.y - size.height as f64 - 6.0 };
        let _ = w.set_position(PhysicalPosition::new(x, y));
    } else {
        let _ = w.center();
    }
    let _ = w.show();
    let _ = w.set_focus();
    let _ = w.emit("shown", ());
}

/// Show the popover (centred) even if it is hidden; leave it up if it already is.
fn show_popover(app_handle: &AppHandle) {
    if app_handle.get_webview_window("main").is_some_and(|w| w.is_visible().unwrap_or(false)) {
        return;
    }
    toggle_popover(app_handle, None);
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        // The single-instance plugin comes first and, with its `deep-link` feature, hands a link opened on
        // Windows or Linux (a second launch) to the deep-link plugin below.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| toggle_popover(app, None)))
        .plugin(tauri_plugin_deep_link::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                // One handler for both keys: the dictation key (hold to talk) and the global key (opens the run bar).
                .with_handler(|app, shortcut, event| {
                    let dict = app.state::<dictation::Live>().settings.lock().unwrap().clone();
                    let is_dictation = dict.enabled && dict.shortcut.parse::<Shortcut>().map(|k| &k == shortcut).unwrap_or(false);
                    if is_dictation {
                        dictation_key(app, event.state());
                    } else if event.state() == ShortcutState::Pressed {
                        toggle_bar(app);
                    }
                })
                .build(),
        )
        .plugin(tauri_plugin_autostart::init(tauri_plugin_autostart::MacosLauncher::LaunchAgent, None))
        .setup(|app| {
            #[cfg(target_os = "macos")]
            app.set_activation_policy(tauri::ActivationPolicy::Accessory);

            app.manage(updates::Pending::default());
            app.manage(dictation::Live::default());
            app.manage(TrayDisc(Mutex::new(None)));
            let dir = app.path().app_config_dir().expect("config dir");
            let prefs = shortcut::Prefs::load(&dir);
            app.manage(App {
                store: store::Store::load(dir.clone()),
                prefs: Mutex::new(prefs.clone()),
                deep: biometric::Prefs::load(dir.clone()),
                config_dir: dir,
                http: api::client(),
                last: Mutex::new(HashMap::new()),
                notified: Mutex::new(HashSet::new()),
                inbox_primed: Mutex::new(HashSet::new()),
                live: Mutex::new(HashSet::new()),
                followers: Mutex::new(HashMap::new()),
                refreshing: Mutex::new(HashMap::new()),
                route: Mutex::new(HashMap::new()),
                reach_read: Mutex::new(HashMap::new()),
                hub_box: Mutex::new(None),
                hub_jar: hub::Jar::default(),
                renewing: tokio::sync::Mutex::new(()),
                meshd: meshd::Meshd::new(meshd::binary().is_some()),
                via_meshd: Mutex::new(HashSet::new()),
                data_dir: app.path().app_data_dir().expect("data dir"),
            });
            // The built-in mesh client comes back on for the box it was switched on for.
            {
                let state = app.state::<App>();
                if let Some(b) = state.store.list().into_iter().find(|b| b.meshd_on && b.mesh_control.is_some()) {
                    let _ = start_meshd(app.handle(), &state, &b, None);
                }
            }

            let needs = MenuItem::with_id(app, "needs", "Nothing needs you", true, None::<&str>)?;
            app.manage(NeedsItem(needs.clone()));
            let show = MenuItem::with_id(app, "show", "Show OneMind", true, None::<&str>)?;
            let dash = MenuItem::with_id(app, "dashboard", "Open dashboard", true, None::<&str>)?;
            let first_name = app.state::<App>().store.list().into_iter().next().map(|b| b.name);
            let state = MenuItem::with_id(app, "state", files::state_line(first_name.as_deref(), None), false, None::<&str>)?;
            app.manage(StateItem(state.clone()));
            let stop = MenuItem::with_id(app, "stop", "Stop…", true, None::<&str>)?;
            let files = MenuItem::with_id(app, "files", files::label(std::env::consts::OS), true, None::<&str>)?;
            let sep = PredefinedMenuItem::separator(app)?;
            let quit = MenuItem::with_id(app, "quit", "Quit OneMind", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&needs, &state, &show, &dash, &files, &stop, &sep, &quit])?;

            // Application menu: the hub shortcuts, and the Edit items a web view needs for copy and paste.
            let hub_open = MenuItem::with_id(app, "hub", "Open hub", true, Some("CmdOrCtrl+Shift+H"))?;
            let ask = MenuItem::with_id(app, "ask", "Ask or search", true, Some("Alt+Space"))?;
            let cmdbar = MenuItem::with_id(app, "cmdbar", "Command bar", true, Some("CmdOrCtrl+K"))?;
            let (msep, hide, appquit) = (PredefinedMenuItem::separator(app)?, PredefinedMenuItem::hide(app, None)?, PredefinedMenuItem::quit(app, None)?);
            let app_menu = Submenu::with_items(app, "OneMind", true, &[&hub_open, &ask, &cmdbar, &msep, &hide, &appquit])?;
            // Go: Space 1 to 9 on Option+1 to 9, the same keys the dashboard answers inside the window.
            let spaces = (1..=9u8)
                .map(|n| MenuItem::with_id(app, format!("space-{n}"), format!("Space {n}"), true, Some(format!("Alt+{n}"))))
                .collect::<Result<Vec<_>, _>>()?;
            let go_items: Vec<&dyn tauri::menu::IsMenuItem<Wry>> = spaces.iter().map(|i| i as &dyn tauri::menu::IsMenuItem<Wry>).collect();
            let go_menu = Submenu::with_items(app, "Go", true, &go_items)?;
            let (undo, redo, esep) = (PredefinedMenuItem::undo(app, None)?, PredefinedMenuItem::redo(app, None)?, PredefinedMenuItem::separator(app)?);
            let (cut, copy, paste, all) = (
                PredefinedMenuItem::cut(app, None)?,
                PredefinedMenuItem::copy(app, None)?,
                PredefinedMenuItem::paste(app, None)?,
                PredefinedMenuItem::select_all(app, None)?,
            );
            let edit_menu = Submenu::with_items(app, "Edit", true, &[&undo, &redo, &esep, &cut, &copy, &paste, &all])?;
            let (minimize, close) = (PredefinedMenuItem::minimize(app, None)?, PredefinedMenuItem::close_window(app, None)?);
            let window_menu = Submenu::with_items(app, "Window", true, &[&minimize, &close])?;
            app.set_menu(Menu::with_items(app, &[&app_menu, &edit_menu, &go_menu, &window_menu])?)?;
            app.on_menu_event(|app, ev| match ev.id().as_ref() {
                "hub" | "ask" | "cmdbar" => focus_runbar(app),
                id => {
                    if let Some(n) = id.strip_prefix("space-").and_then(|n| n.parse::<u8>().ok()) {
                        go_space(app, n);
                    }
                }
            });

            let icon = tauri::image::Image::from_bytes(include_bytes!("../icons/tray/44x44.png"))?;
            TrayIconBuilder::with_id("main")
                .icon(icon)
                .icon_as_template(true)
                .tooltip("OneMind")
                .menu(&menu)
                // Linux trays (StatusNotifier / AppIndicator) send no click events, so the menu
                // opens on every click there and "Show OneMind" is how the popover is reached.
                .show_menu_on_left_click(cfg!(target_os = "linux"))
                .on_menu_event(|app, ev| {
                    let first = app.state::<App>().store.list().into_iter().next();
                    match ev.id().as_ref() {
                        "show" | "needs" => toggle_popover(app, None),
                        // Stop opens the popover on its confirm sheet; nothing is stopped by this click.
                        "stop" => {
                            show_popover(app);
                            let _ = app.emit("open-stop", ());
                        }
                        "dashboard" => {
                            if let Some(b) = first {
                                let _ = app.opener().open_url(&b.url, None::<&str>);
                            } else {
                                toggle_popover(app, None);
                            }
                        }
                        "files" => {
                            if let Some(b) = first {
                                let handle = app.clone();
                                tauri::async_runtime::spawn(async move {
                                    let _ = open_files_for(&handle, &b.id).await;
                                });
                            } else {
                                toggle_popover(app, None);
                            }
                        }
                        "quit" => app.exit(0),
                        _ => {}
                    }
                })
                .on_tray_icon_event(|tray, ev| {
                    if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, rect, .. } = ev {
                        toggle_popover(tray.app_handle(), Some(rect));
                    }
                })
                .build(app)?;

            if let Some(w) = app.get_webview_window("main") {
                let w2 = w.clone();
                w.on_window_event(move |e| {
                    if let WindowEvent::Focused(false) = e {
                        if std::env::var_os("ONEMIND_DESKTOP_PIN").is_none() {
                            let _ = w2.hide();
                        }
                    }
                });
                // First run: nothing paired yet, so open the popover to start pairing.
                if app.state::<App>().store.list().is_empty() || std::env::var_os("ONEMIND_DESKTOP_PIN").is_some() {
                    let _ = w.center();
                    let _ = w.show();
                }
            }
            // Links: `onemind://` and `onemind-join:` (deeplink.rs). macOS delivers them to the running app;
            // Windows and Linux register the schemes at run time.
            #[cfg(any(windows, target_os = "linux"))]
            let _ = app.deep_link().register_all();
            let links = app.handle().clone();
            app.deep_link().on_open_url(move |ev| {
                for u in ev.urls() {
                    route_link(&links, u.as_str(), None);
                }
            });
            // The app was started by a link: open it once the first window exists.
            if let Ok(Some(urls)) = app.deep_link().get_current() {
                let first = app.handle().clone();
                tauri::async_runtime::spawn(async move {
                    tokio::time::sleep(Duration::from_millis(800)).await;
                    for u in urls {
                        route_link(&first, u.as_str(), None);
                    }
                });
            }
            // A click on a banner opens the item it is about. The banner has no buttons, and a click
            // only shows the item.
            let clicks = app.handle().clone();
            let _ = app.notification().on_action(move |a| {
                if a.action_id() != "tap" {
                    return;
                }
                let extra = |k: &str| a.notification().and_then(|n| n.extra().get(k)).and_then(|v| v.as_str()).map(str::to_string);
                if let Some(open) = extra("open") {
                    let (h, bx) = (clicks.clone(), extra("box"));
                    tauri::async_runtime::spawn(async move { route_link(&h, &open, bx.as_deref()) });
                }
            });

            // The floating bar closes when it loses focus, like the popover (unless pinned for screenshots).
            if let Some(b) = app.get_webview_window(bar::LABEL) {
                let b2 = b.clone();
                b.on_window_event(move |e| {
                    if let WindowEvent::Focused(false) = e {
                        if std::env::var_os("ONEMIND_DESKTOP_PIN").is_none() {
                            let _ = b2.hide();
                        }
                    }
                });
            }
            // The system-wide key. A key the OS refuses is reported in the popover (shortcut_get: active=false).
            if !prefs.global_key.is_empty() {
                let _ = app.global_shortcut().register(prefs.global_key.as_str());
            }
            {
                let dir = app.path().app_data_dir().unwrap_or_default();
                *app.state::<dictation::Live>().settings.lock().unwrap() = dictation::load(&dir);
                // A key another app already owns leaves dictation off; the card says so when asked.
                let _ = dictation_apply(app.handle());
            }
            spawn_poller(app.handle().clone());
            updates::spawn_checker(app.handle().clone(), update_source);
            Ok(())
        })
        .register_asynchronous_uri_scheme_protocol(hub::SCHEME, |ctx, request, responder| {
            let handle = ctx.app_handle().clone();
            tauri::async_runtime::spawn(async move {
                let resp = hub_answer(&handle, request).await;
                responder.respond(resp.map(std::borrow::Cow::Owned));
            });
        })
        .invoke_handler(tauri::generate_handler![
            list_boxes,
            discover,
            pair,
            join_box,
            remove_box,
            set_path,
            set_mode,
            stop_apply,
            search_box,
            mesh_info,
            mesh_trust,
            mesh_request,
            mesh_connect,
            meshd_status,
            meshd_set,
            open_hub,
            open_hub_link,
            refresh,
            open_dashboard,
            open_link,
            open_approvals,
            approval,
            decide,
            deep_get,
            deep_set,
            inbox,
            inbox_read,
            open_files,
            manage_apps,
            manage_plan,
            manage_request,
            manage_backups,
            manage_backup_request,
            manage_settings,
            manage_settings_save,
            dictation_state,
            dictation_set,
            dictation_open_accessibility,
            dictation_model,
            update_check,
            update_install,
            autostart_get,
            autostart_set,
            shortcut_get,
            shortcut_set,
            bar_state,
            bar_submit,
            bar_go,
            hide,
            quit
        ])
        .build(tauri::generate_context!())
        .expect("error while running OneMind desktop")
        .run(|app_handle, event| {
            // Quitting ends the mesh node with the app (it would also exit when its stdin closes).
            if let tauri::RunEvent::Exit = event {
                if let Some(app) = app_handle.try_state::<App>() {
                    app.meshd.stop_now();
                }
            }
        });
}
