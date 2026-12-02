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
mod deeplink;
mod discovery;
mod events;
mod files;
mod hub;
mod inbox;
mod join;
mod joinlink;
mod manage;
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
use tauri_plugin_deep_link::DeepLinkExt;
use tauri_plugin_global_shortcut::{GlobalShortcutExt, ShortcutState};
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

struct App {
    store: store::Store,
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
    /// The path each box is reached over right now (path.rs). Absent: not decided yet (home).
    route: Mutex<HashMap<String, path::Route>>,
    /// The box the hub window shows, and that window's cookies (hub.rs).
    hub_box: Mutex<Option<String>>,
    hub_jar: hub::Jar,
    /// Choices that belong to this computer (the global key), and where they are saved.
    prefs: Mutex<shortcut::Prefs>,
    config_dir: std::path::PathBuf,
    /// Held while a refresh token is traded (renew_token).
    renewing: tokio::sync::Mutex<()>,
}

#[derive(Serialize)]
struct BoxView {
    #[serde(flatten)]
    saved: store::SavedBox,
    has_token: bool,
    /// True while the box's event stream is open (updates arrive within seconds).
    live: bool,
    /// The path in use: `lan` or `mesh` (path.rs).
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
fn http_for(app: &App, b: &store::SavedBox, stream: bool) -> Result<reqwest::Client, String> {
    match &b.ca_der {
        Some(hex) => join::pinned_client(&join::from_hex(hex).ok_or("ca_invalid")?, stream),
        None if stream => Ok(api::stream_client()),
        None => Ok(app.http.clone()),
    }
}

/// The box over the path in use now (the last one `routed` chose; home before the first choice).
fn current(app: &App, b: &store::SavedBox) -> store::SavedBox {
    let r = app.route.lock().unwrap().get(&b.id).copied().unwrap_or(path::Route::Lan);
    path::with_route(b, r)
}

/// Choose the path for a box with a mesh address: probe the paths its preference allows over the
/// pinned client and keep the answer. With no mesh address nothing is probed. When no allowed path
/// answers, the last path stays (the status then reports the box as not reachable).
async fn routed(app: &App, b: &store::SavedBox) -> store::SavedBox {
    let Some(mesh) = b.mesh_url.as_deref() else { return b.clone() };
    let Ok(http) = http_for(app, b, false) else { return current(app, b) };
    let lan_up = b.path_pref != path::MESH_PREF && discovery::probe(&http, &b.url).await;
    let mesh_up = b.path_pref != path::LAN_PREF && !(b.path_pref == path::AUTO && lan_up) && discovery::probe(&http, mesh).await;
    match path::pick(&b.path_pref, true, lan_up, mesh_up) {
        Some(r) => {
            app.route.lock().unwrap().insert(b.id.clone(), r);
            path::with_route(b, r)
        }
        None => current(app, b),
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
            route: route.get(&b.id).copied().unwrap_or(path::Route::Lan),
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
    let saved = store::SavedBox { id, name, url: base, insecure, ca_der: None, mesh_url: None, path_pref: path::default_pref() };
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
    // The address that answered may be the mesh one; the saved home address stays the link's hub.
    let mesh_url = path::mesh_from_link(&input.link);
    let home = path::home_for(&base, mesh_url.as_deref(), &target.bases[0]);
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
    let saved = store::SavedBox { id, name, url: home, insecure: false, ca_der, mesh_url, path_pref: path::default_pref() };
    app.store.upsert(saved.clone())?;
    refresh_one(&app_handle, &saved).await;
    ensure_followers(&app_handle);
    Ok(saved)
}

/// Choose how this box is reached: `auto`, `lan` (home network) or `mesh` (away). Applies at once.
#[tauri::command]
async fn set_path(app_handle: AppHandle, app: State<'_, App>, id: String, pref: String) -> Result<(), String> {
    if !path::pref_valid(&pref) {
        return Err("invalid_path".into());
    }
    let mut b = app.store.get(&id).ok_or("unknown_box")?;
    if pref == path::MESH_PREF && b.mesh_url.is_none() {
        return Err("no_mesh_address".into());
    }
    b.path_pref = pref;
    app.store.upsert(b.clone())?;
    refresh_one(&app_handle, &b).await;
    Ok(())
}

#[tauri::command]
fn remove_box(app_handle: AppHandle, app: State<'_, App>, id: String) -> Result<(), String> {
    store::delete_token(&id);
    app.store.remove(&id)?;
    app.last.lock().unwrap().remove(&id);
    app.inbox_primed.lock().unwrap().remove(&id);
    app.refreshing.lock().unwrap().remove(&id);
    app.route.lock().unwrap().remove(&id);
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
    let out = approvals::decide(&http_for(&app, &b, false)?, &b.url, &t, &action_id, &decision, plan_sha256.as_deref(), reason.as_deref(), me.as_ref())
        .await
        .map_err(|e| e.code())?;
    refresh_one(&app_handle, &b).await;
    Ok(out)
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
                match renew(&app, b, &http, &st, &t).await {
                    Some(fresh) => api::status(&http, &b.id, &b.url, &fresh).await,
                    None => st,
                }
            }
            None => {
                let mut s = api::status(&http, &b.id, &b.url, "").await;
                s.error = Some("token_missing".into());
                s
            }
        },
    };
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
    let unread: usize = last.values().map(|s| s.inbox.as_ref().map_or(0, Vec::len)).sum();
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
        let mut parts = Vec::new();
        if pending > 0 {
            parts.push(format!("{pending} waiting for approval"));
        }
        if alerts > 0 {
            parts.push(format!("{alerts} open alert(s)"));
        }
        if unread > 0 {
            parts.push(format!("{unread} unread"));
        }
        if down > 0 {
            parts.push(format!("{down} box(es) unreachable"));
        }
        let tip = if parts.is_empty() { "OneMind: nothing needs you".to_string() } else { format!("OneMind: {}", parts.join(", ")) };
        let _ = tray.set_tooltip(Some(&tip));
        #[cfg(target_os = "macos")]
        let _ = tray.set_title(if needs > 0 { Some(needs.to_string()) } else { None::<String> });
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
                .with_handler(|app, _key, ev| {
                    if ev.state() == ShortcutState::Pressed {
                        focus_runbar(app);
                    }
                })
                .build(),
        )
        .plugin(tauri_plugin_autostart::init(tauri_plugin_autostart::MacosLauncher::LaunchAgent, None))
        .setup(|app| {
            #[cfg(target_os = "macos")]
            app.set_activation_policy(tauri::ActivationPolicy::Accessory);

            app.manage(updates::Pending::default());
            let dir = app.path().app_config_dir().expect("config dir");
            let prefs = shortcut::Prefs::load(&dir);
            app.manage(App {
                store: store::Store::load(dir.clone()),
                prefs: Mutex::new(prefs.clone()),
                config_dir: dir,
                http: api::client(),
                last: Mutex::new(HashMap::new()),
                notified: Mutex::new(HashSet::new()),
                inbox_primed: Mutex::new(HashSet::new()),
                live: Mutex::new(HashSet::new()),
                followers: Mutex::new(HashMap::new()),
                refreshing: Mutex::new(HashMap::new()),
                route: Mutex::new(HashMap::new()),
                hub_box: Mutex::new(None),
                hub_jar: hub::Jar::default(),
                renewing: tokio::sync::Mutex::new(()),
            });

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

            // The system-wide key. A key the OS refuses is reported in the popover (shortcut_get: active=false).
            if !prefs.global_key.is_empty() {
                let _ = app.global_shortcut().register(prefs.global_key.as_str());
            }
            spawn_poller(app.handle().clone());
            updates::spawn_checker(app.handle().clone());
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
            open_hub,
            open_hub_link,
            refresh,
            open_dashboard,
            open_link,
            open_approvals,
            approval,
            decide,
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
            updates::update_check,
            updates::update_install,
            autostart_get,
            autostart_set,
            shortcut_get,
            shortcut_set,
            hide,
            quit
        ])
        .run(tauri::generate_context!())
        .expect("error while running OneMind desktop");
}
