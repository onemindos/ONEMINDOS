// SPDX-License-Identifier: Apache-2.0

package netset

import (
	"context"
	"encoding/hex"
	"net/netip"
	"os"
	"slices"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"

	"github.com/godbus/dbus/v5"
)

const (
	nmDevice       = nmBus + ".Device"
	nmWireless     = nmDevice + ".Wireless"
	nmAP           = nmBus + ".AccessPoint"
	nmActive       = nmBus + ".Connection.Active"
	nmProfile      = nmBus + ".Settings.Connection"
	wifiWindow     = 120 * time.Second
	wifiActivation = 30 * time.Second
)

type WiFiNetwork struct {
	Interface string   `json:"interface"`
	AP        string   `json:"ap"`
	Name      string   `json:"name"`
	Strength  byte     `json:"strength"`
	Security  string   `json:"security"`
	Profile   string   `json:"profile,omitempty"`
	Zone      string   `json:"zone,omitempty"`
	Connected bool     `json:"connected"`
	JoinZones []string `json:"join_zones,omitempty"`
}

type WiFiChange struct {
	ActionID  string    `json:"action_id"`
	Interface string    `json:"interface"`
	Name      string    `json:"name"`
	Address   string    `json:"address,omitempty"`
	Deadline  time.Time `json:"deadline"`
	Result    string    `json:"result"`
	Zone      string    `json:"zone"`
	CanKeep   bool      `json:"can_keep"`
}

type WiFiView struct {
	Available       bool          `json:"available"`
	CanJoin         bool          `json:"can_join"`
	RecoveryPending bool          `json:"recovery_pending"`
	ScanFresh       *bool         `json:"scan_fresh,omitempty"`
	Message         string        `json:"message,omitempty"`
	Networks        []WiFiNetwork `json:"networks"`
	Change          *WiFiChange   `json:"change,omitempty"`
}

type WiFiRequest struct {
	ActionID string `json:"action_id"`
	WiFiNetwork
	Password string `json:"password,omitempty"`
}

type wifiTrial struct {
	WiFiChange
	checkpoint, device, profile, active dbus.ObjectPath
	previous                            wifiBaseline
	created                             bool
	security, bssid, owner, keptResult  string
	ap                                  dbus.ObjectPath
}

// Only identity and policy data are retained from the pre-trial connection.
type wifiBaseline struct {
	adapter, uuid, ssid, security, bssid, zone, keyManagement, protocols string
}

type nmWiFi struct {
	owner string
	call  func(context.Context, dbus.ObjectPath, string, ...any) *dbus.Call
	close func() error
	ctx   context.Context
	watch func(context.Context, dbus.ObjectPath) (<-chan *dbus.Signal, error)
}

type nmSettings map[string]map[string]dbus.Variant

func nmRead[T any](nm nmWiFi, path dbus.ObjectPath, iface, prop string) (value T, ok bool) {
	var v dbus.Variant
	err := nm.call(nm.ctx, path, "org.freedesktop.DBus.Properties.Get", iface, prop).Store(&v)
	if err == nil {
		value, ok = v.Value().(T)
	}
	return
}

func (nm nmWiFi) manager(method string, args ...any) *dbus.Call {
	return nm.call(nm.ctx, nmPath, nmBus+"."+method, args...)
}

func (nm nmWiFi) settings(path dbus.ObjectPath) (nmSettings, bool) {
	var settings nmSettings
	err := nm.call(nm.ctx, path, nmProfile+".GetSettings").Store(&settings)
	return settings, err == nil
}

func wifiSupported() bool {
	stack, err := os.ReadFile("/usr/lib/onemind/network-stack")
	return err == nil && strings.TrimSpace(string(stack)) == "networkmanager"
}

func (m *Manager) openWiFi(ctx context.Context) (nmWiFi, error) {
	if m.wifiDial != nil {
		return m.wifiDial(ctx)
	}
	if !wifiSupported() {
		return nmWiFi{}, refuse("wifi_unavailable", "Wi-Fi connections require a NetworkManager image.")
	}
	bus, err := dbus.ConnectSystemBus()
	if err != nil {
		return nmWiFi{}, refuse("wifi_unavailable", "The system network service is unavailable.")
	}
	var owner string
	if err := bus.BusObject().CallWithContext(ctx, "org.freedesktop.DBus.GetNameOwner", 0, nmBus).Store(&owner); err != nil {
		_ = bus.Close()
		return nmWiFi{}, refuse("wifi_unavailable", "NetworkManager is not running.")
	}
	var busID string
	if err := bus.BusObject().CallWithContext(ctx, "org.freedesktop.DBus.GetId", 0).Store(&busID); err != nil {
		_ = bus.Close()
		return nmWiFi{}, refuse("wifi_unavailable", "The system network service could not be identified.")
	}
	return nmWiFi{owner: busID + "/" + owner, ctx: ctx, close: bus.Close,
		watch: func(ctx context.Context, device dbus.ObjectPath) (<-chan *dbus.Signal, error) {
			signals := make(chan *dbus.Signal, 64)
			bus.Signal(signals)
			err := bus.AddMatchSignalContext(ctx, dbus.WithMatchSender(owner), dbus.WithMatchObjectPath(device),
				dbus.WithMatchInterface(nmDevice), dbus.WithMatchMember("StateChanged"))
			return signals, err
		},
		call: func(ctx context.Context, path dbus.ObjectPath, method string, args ...any) *dbus.Call {
			return bus.Object(owner, path).CallWithContext(ctx, method, dbus.FlagNoAutoStart, args...)
		},
	}, nil
}

func wifiSecurity(flags, wpa, rsn uint32) string {
	const privacy, psk, sae = 1, 0x100, 0x400
	switch {
	case rsn&sae != 0:
		return "sae"
	case rsn&psk != 0:
		return "wpa-psk"
	case flags&privacy == 0 && wpa == 0 && rsn == 0:
		return "open"
	default:
		return "unsupported"
	}
}

func validWiFiName(name string) bool {
	return name != "" && len(name) <= 32 && utf8.ValidString(name) && !strings.ContainsFunc(name, unicode.IsControl)
}

func (nm nmWiFi) accessPoint(path dbus.ObjectPath, iface string) (WiFiNetwork, bool) {
	ssid, ok := nmRead[[]byte](nm, path, nmAP, "Ssid")
	if !ok || !validWiFiName(string(ssid)) {
		return WiFiNetwork{}, false
	}
	flags, f := nmRead[uint32](nm, path, nmAP, "Flags")
	wpa, w := nmRead[uint32](nm, path, nmAP, "WpaFlags")
	rsn, r := nmRead[uint32](nm, path, nmAP, "RsnFlags")
	strength, _ := nmRead[byte](nm, path, nmAP, "Strength")
	return WiFiNetwork{Interface: iface, AP: string(path), Name: string(ssid), Strength: strength, Security: wifiSecurity(flags, wpa, rsn)}, f && w && r
}

func (nm nmWiFi) adapter(path dbus.ObjectPath) (string, bool) {
	kind, k := nmRead[uint32](nm, path, nmDevice, "DeviceType")
	managed, g := nmRead[bool](nm, path, nmDevice, "Managed")
	iface, n := nmRead[string](nm, path, nmDevice, "Interface")
	return iface, k && g && n && kind == 2 && managed && ifaceRe.MatchString(iface)
}

func (nm nmWiFi) device(iface string) (dbus.ObjectPath, bool) {
	var path dbus.ObjectPath
	if err := nm.manager("GetDeviceByIpIface", iface).Store(&path); err != nil {
		return "", false
	}
	name, ok := nm.adapter(path)
	return path, ok && name == iface
}

func (nm nmWiFi) profileFor(dev dbus.ObjectPath, ap WiFiNetwork) (string, string) {
	profiles, _ := nmRead[[]dbus.ObjectPath](nm, dev, nmDevice, "AvailableConnections")
	for _, p := range profiles {
		s, ok := nm.settings(p)
		if !ok {
			continue
		}
		ssid, _ := s["802-11-wireless"]["ssid"].Value().([]byte)
		security := s["802-11-wireless-security"]
		key, _ := security["key-mgmt"].Value().(string)
		protocols, _ := security["proto"].Value().([]string)
		if key == "wpa-psk" && !slices.Equal(protocols, []string{"rsn"}) {
			continue
		}
		zone, _ := s["connection"]["zone"].Value().(string)
		if zone == "" {
			zone = "home"
		}
		if string(ssid) == ap.Name && (key == ap.Security || (key == "" && ap.Security == "open")) && (zone == "home" || zone == "away") {
			return string(p), zone
		}
	}
	return "", ""
}

func (m *Manager) WiFi(ctx context.Context, scan bool) WiFiView {
	view := WiFiView{Networks: []WiFiNetwork{}}
	ctx, cancel := context.WithTimeout(ctx, 4*time.Second)
	defer cancel()
	nm, err := m.openWiFi(ctx)
	if err != nil {
		view.Message = "Wi-Fi is unavailable on this box."
		return view
	}
	defer nm.close()
	var devices []dbus.ObjectPath
	if nm.manager("GetDevices").Store(&devices) != nil {
		view.Message = "Wi-Fi could not be read. Try again."
		return view
	}
	view.Available = true
	firewallReady := m.WiFiProtected != nil && m.WiFiProtected(ctx)
	if !firewallReady {
		view.Message = "Wi-Fi changes require the network firewall to be active."
	}
	for _, path := range devices {
		iface, ok := nm.adapter(path)
		if !ok {
			continue
		}
		if scan {
			fresh := nm.scan(path)
			if view.ScanFresh == nil || !fresh {
				view.ScanFresh = &fresh
			}
		}
		aps, _ := nmRead[[]dbus.ObjectPath](nm, path, nmWireless, "AccessPoints")
		active, _ := nmRead[dbus.ObjectPath](nm, path, nmWireless, "ActiveAccessPoint")
		for _, ap := range aps {
			if row, ok := nm.accessPoint(ap, iface); ok {
				row.Profile, row.Zone = nm.profileFor(path, row)
				row.Connected = ap == active
				if firewallReady && !row.Connected && row.Security != "unsupported" {
					for _, zone := range []string{"home", "away"} {
						if (row.Zone == "" || zone == row.Zone) && m.peerSupports(ctx, iface, zone) {
							row.JoinZones = append(row.JoinZones, zone)
						}
					}
					view.CanJoin = view.CanJoin || len(row.JoinZones) != 0
				}
				view.Networks = append(view.Networks, row)
			}
		}
	}
	if m.mu.TryLock() {
		defer m.mu.Unlock()
		if m.wifi != nil {
			m.refreshWiFi(nm)
			change := m.wifi.WiFiChange
			view.Change = &change
		} else {
			checkpoints, known := nmRead[[]dbus.ObjectPath](nm, nmPath, nmBus, "Checkpoints")
			view.RecoveryPending = !known || len(checkpoints) != 0
		}
	} else {
		view.RecoveryPending = true
	}
	if !view.CanJoin && (firewallReady || m.WiFiPeerSupports == nil || m.WiFiPeerVerified == nil) {
		view.Message = "Switching Wi-Fi is unavailable here. OneMind cannot verify an independent device on the new path."
	}
	if view.Change != nil && (view.Change.Result == "recovering" || view.Change.Result == "recovery_unverified" || view.Change.Result == "observing" || view.Change.Result == "connection_unverified") {
		view.RecoveryPending = true
	}
	if view.Change != nil && view.Change.Result == "pending_confirmation" {
		view.CanJoin = false
	}
	if view.RecoveryPending {
		view.CanJoin = false
		view.Message = "The previous connection has not been verified. Refresh Wi-Fi status before another switch."
	}
	return view
}

// RequestScan returning only means NetworkManager accepted the request. LastScan
// changes after the driver returns, so a bounded wait distinguishes stale results.
func (nm nmWiFi) scan(device dbus.ObjectPath) bool {
	ctx, cancel := context.WithTimeout(nm.ctx, 2*time.Second)
	defer cancel()
	nm.ctx = ctx
	last, ok := nmRead[int64](nm, device, nmWireless, "LastScan")
	if !ok || nm.call(ctx, device, nmWireless+".RequestScan", map[string]dbus.Variant{}).Err != nil {
		return false
	}
	ticker := time.NewTicker(200 * time.Millisecond)
	defer ticker.Stop()
	for {
		select {
		case <-ctx.Done():
			return false
		case <-ticker.C:
			if observed, ok := nmRead[int64](nm, device, nmWireless, "LastScan"); ok && observed > last {
				return true
			}
		}
	}
}

func wifiProfile(req WiFiRequest) nmSettings {
	s := nmSettings{
		"connection": {"id": dbus.MakeVariant(req.Name), "type": dbus.MakeVariant("802-11-wireless"),
			"interface-name": dbus.MakeVariant(req.Interface), "zone": dbus.MakeVariant(req.Zone)},
		"802-11-wireless": {"ssid": dbus.MakeVariant([]byte(req.Name)), "mode": dbus.MakeVariant("infrastructure")},
		"ipv4":            {"method": dbus.MakeVariant("auto"), "may-fail": dbus.MakeVariant(false)},
	}
	if req.Security != "open" {
		s["802-11-wireless-security"] = map[string]dbus.Variant{
			"key-mgmt": dbus.MakeVariant(req.Security), "psk": dbus.MakeVariant(req.Password),
		}
		if req.Security == "wpa-psk" {
			s["802-11-wireless-security"]["proto"] = dbus.MakeVariant([]string{"rsn"})
		}
	}
	return s
}

func validWiFiPassword(security, password string) bool {
	if security == "open" {
		return password == ""
	}
	if security == "sae" {
		return password != "" && len(password) <= 64 && utf8.ValidString(password) && !strings.ContainsFunc(password, unicode.IsControl)
	}
	if security != "wpa-psk" {
		return false
	}
	if len(password) == 64 {
		_, err := hex.DecodeString(password)
		return err == nil
	}
	return len(password) >= 8 && len(password) <= 63 && !strings.ContainsFunc(password, func(r rune) bool { return r < 32 || r > 126 })
}

func (nm nmWiFi) activeProfile(device dbus.ObjectPath) (dbus.ObjectPath, dbus.ObjectPath, bool) {
	active, ok := nmRead[dbus.ObjectPath](nm, device, nmDevice, "ActiveConnection")
	if !ok || active == "/" {
		return active, active, ok
	}
	profile, ok := nmRead[dbus.ObjectPath](nm, active, nmActive, "Connection")
	return active, profile, ok
}

// Empty with known=false means readback is incomplete. A known empty value
// means the approved connection or network identity no longer matches.
func (nm nmWiFi) trialAddress(w *wifiTrial) (address string, known bool) {
	active, profile, ok := nm.activeProfile(w.device)
	if !ok {
		return "", false
	}
	if active == "/" {
		state, known := nmRead[uint32](nm, w.device, nmDevice, "State")
		return "", known && (state == 30 || state == 120)
	}
	if active != w.active || profile != w.profile {
		return "", true
	}
	state, ok := nmRead[uint32](nm, active, nmActive, "State")
	if !ok || state < 2 {
		return "", false
	}
	if state != 2 {
		return "", true
	}
	ap, ok := nmRead[dbus.ObjectPath](nm, w.device, nmWireless, "ActiveAccessPoint")
	if !ok || ap == "/" {
		return "", false
	}
	if w.security == "open" && ap != w.ap {
		return "", true
	}
	found, ok := nm.accessPoint(ap, w.Interface)
	if !ok {
		return "", false
	}
	if found.Name != w.Name || found.Security != w.security {
		return "", true
	}
	if w.security == "open" {
		bssid, ok := nmRead[string](nm, ap, nmAP, "HwAddress")
		if !ok {
			return "", false
		}
		if bssid != w.bssid {
			return "", true
		}
	}
	var settings nmSettings
	var version uint64
	if nm.call(nm.ctx, w.device, nmDevice+".GetAppliedConnection", uint32(0)).Store(&settings, &version) != nil {
		return "", false
	}
	ssid, _ := settings["802-11-wireless"]["ssid"].Value().([]byte)
	zone, _ := settings["connection"]["zone"].Value().(string)
	if zone == "" {
		zone = "home"
	}
	security := settings["802-11-wireless-security"]
	key, _ := security["key-mgmt"].Value().(string)
	protocols, _ := security["proto"].Value().([]string)
	if string(ssid) != w.Name || zone != w.Zone {
		return "", true
	}
	if w.security == "open" {
		if len(security) != 0 {
			return "", true
		}
	} else if key != w.security || (key == "wpa-psk" && !slices.Equal(protocols, []string{"rsn"})) {
		return "", true
	}
	conf, ok := nmRead[dbus.ObjectPath](nm, active, nmActive, "Ip4Config")
	if !ok || conf == "/" {
		return "", false
	}
	addrs, _ := nmRead[[]map[string]dbus.Variant](nm, conf, nmBus+".IP4Config", "AddressData")
	for _, item := range addrs {
		value, _ := item["address"].Value().(string)
		if a, err := netip.ParseAddr(value); err == nil && a.Is4() && a.IsGlobalUnicast() {
			return value, true
		}
	}
	return "", false
}

func (m *Manager) peerSupports(ctx context.Context, iface, zone string) bool {
	return m.WiFiPolicy != nil && m.WiFiPeerVerified != nil && m.WiFiPeerSupports != nil && m.WiFiPeerSupports(ctx, iface, zone)
}

func (m *Manager) trialPolicy(ctx context.Context, w *wifiTrial) (matches, known bool) {
	if m.WiFiPolicy == nil {
		return false, false
	}
	return m.WiFiPolicy(ctx, w.Interface, w.Zone)
}

func (m *Manager) peerVerified(ctx context.Context, w *wifiTrial) bool {
	return m.peerSupports(ctx, w.Interface, w.Zone) && m.WiFiPeerVerified(ctx, w.WiFiChange)
}

func (nm nmWiFi) wifiBaseline(device dbus.ObjectPath, iface string) (wifiBaseline, bool) {
	active, profile, ok := nm.activeProfile(device)
	state, stateKnown := nmRead[uint32](nm, device, nmDevice, "State")
	adapter, adapterKnown := nmRead[string](nm, device, nmWireless, "PermHwAddress")
	if !ok || !stateKnown || !adapterKnown || adapter == "" {
		return wifiBaseline{}, false
	}
	if active == "/" {
		return wifiBaseline{adapter: adapter, zone: "away"}, state == 30
	}
	activeState, activeKnown := nmRead[uint32](nm, active, nmActive, "State")
	ap, apKnown := nmRead[dbus.ObjectPath](nm, device, nmWireless, "ActiveAccessPoint")
	if state != 100 || !activeKnown || activeState != 2 || !apKnown || ap == "/" {
		return wifiBaseline{}, false
	}
	network, networkKnown := nm.accessPoint(ap, iface)
	bssid, bssidKnown := nmRead[string](nm, ap, nmAP, "HwAddress")
	var applied nmSettings
	var version uint64
	if !networkKnown || !bssidKnown || bssid == "" ||
		nm.call(nm.ctx, device, nmDevice+".GetAppliedConnection", uint32(0)).Store(&applied, &version) != nil {
		return wifiBaseline{}, false
	}
	uuid, _ := applied["connection"]["uuid"].Value().(string)
	profileUUID, known := nmRead[string](nm, active, nmActive, "Uuid")
	ssid, _ := applied["802-11-wireless"]["ssid"].Value().([]byte)
	zone, _ := applied["connection"]["zone"].Value().(string)
	if zone == "" {
		zone = "home"
	}
	if !known || uuid == "" || uuid != profileUUID || profile == "/" || string(ssid) != network.Name ||
		(zone != "home" && zone != "away") {
		return wifiBaseline{}, false
	}
	security := applied["802-11-wireless-security"]
	key, _ := security["key-mgmt"].Value().(string)
	protocols, _ := security["proto"].Value().([]string)
	if network.Security != "open" && key == "" {
		return wifiBaseline{}, false
	}
	return wifiBaseline{adapter: adapter, uuid: uuid, ssid: network.Name, security: network.Security, bssid: bssid,
		zone: zone, keyManagement: key, protocols: strings.Join(protocols, ",")}, true
}

func (m *Manager) previousWiFiVerified(nm nmWiFi, w *wifiTrial) bool {
	device, ok := nm.device(w.Interface)
	if !ok || (w.owner != nm.owner && w.previous.uuid == "") || m.WiFiPolicy == nil {
		return false
	}
	current, known := nm.wifiBaseline(device, w.Interface)
	if !known || current != w.previous {
		return false
	}
	matches, policyKnown := m.WiFiPolicy(nm.ctx, w.Interface, current.zone)
	return policyKnown && matches
}

func (m *Manager) refreshWiFi(nm nmWiFi) {
	w := m.wifi
	w.CanKeep = false
	if w.owner != nm.owner {
		w.Result = "recovery_unverified"
		w.Address = ""
		points, known := nmRead[[]dbus.ObjectPath](nm, nmPath, nmBus, "Checkpoints")
		if w.keptResult == "" && known && len(points) == 0 && m.previousWiFiVerified(nm, w) {
			w.Result = "previous_verified"
		}
		return
	}
	if w.keptResult != "" {
		address, known := nm.trialAddress(w)
		matches, policyKnown := m.trialPolicy(nm.ctx, w)
		switch {
		case known && address == "" || policyKnown && !matches:
			w.Result = "connection_lost"
			w.Address = ""
		case !known || !policyKnown:
			w.Result = "connection_unverified"
			w.Address = ""
		default:
			w.Result = w.keptResult
			w.Address = address
		}
		return
	}
	if w.Result != "pending_confirmation" && w.Result != "observing" && w.Result != "recovering" && w.Result != "recovery_unverified" {
		return
	}
	points, ok := nmRead[[]dbus.ObjectPath](nm, nmPath, nmBus, "Checkpoints")
	if !ok {
		if w.Result == "pending_confirmation" {
			w.Result = "observing"
		}
		return
	}
	if slices.Contains(points, w.checkpoint) {
		if w.Result == "pending_confirmation" || w.Result == "observing" {
			if !m.now().Before(w.Deadline) {
				w.Result = "recovering"
				return
			}
			address, known := nm.trialAddress(w)
			matches, policyKnown := m.trialPolicy(nm.ctx, w)
			if (known && address != w.Address) || (policyKnown && !matches) {
				w.Result = "recovering"
				_ = nm.manager("CheckpointRollback", w.checkpoint).Err
			} else if !known || !policyKnown {
				w.Result = "observing"
			} else {
				w.Result = "pending_confirmation"
				w.CanKeep = m.peerVerified(nm.ctx, w)
			}
		}
		return
	}
	w.Address = ""
	if len(points) == 0 && m.previousWiFiVerified(nm, w) {
		w.Result = "rolled_back"
	} else {
		w.Result = "recovery_unverified"
	}
}

func (m *Manager) JoinWiFi(ctx context.Context, req WiFiRequest) (WiFiChange, error) {
	ctx, cancel := context.WithTimeout(ctx, wifiActivation)
	defer cancel()
	if !actionIDRe.MatchString(req.ActionID) || !ifaceRe.MatchString(req.Interface) || !validWiFiName(req.Name) ||
		(req.Zone != "home" && req.Zone != "away") || (req.Profile == "" && !validWiFiPassword(req.Security, req.Password)) ||
		(req.Profile != "" && req.Password != "") {
		return WiFiChange{}, refuse("invalid_network", "Select an available network and supply the required credentials.")
	}
	if !m.lockWithin(ctx, 2*time.Second) {
		return WiFiChange{}, refuse("change_pending", "Another network change is in progress.")
	}
	defer m.mu.Unlock()
	if !m.peerSupports(ctx, req.Interface, req.Zone) {
		return WiFiChange{}, refuse("reachability_unavailable", "An independent device cannot be verified on this adapter and zone.")
	}
	nm, err := m.openWiFi(ctx)
	if err != nil {
		return WiFiChange{}, err
	}
	defer nm.close()
	if m.WiFiProtected == nil || !m.WiFiProtected(ctx) {
		return WiFiChange{}, refuse("firewall_unavailable", "The network firewall must be active before joining Wi-Fi.")
	}
	if m.wifi != nil {
		m.refreshWiFi(nm)
		switch m.wifi.Result {
		case "observing", "recovering", "recovery_unverified", "pending_confirmation", "connection_unverified":
			return WiFiChange{}, refuse("change_pending", "The previous connection has not been verified.")
		}
	}
	checkpoints, listed := nmRead[[]dbus.ObjectPath](nm, nmPath, nmBus, "Checkpoints")
	if cur, _ := m.load(); cur != nil && cur.Deadline.After(m.now()) || !listed || len(checkpoints) != 0 {
		return WiFiChange{}, refuse("change_pending", "Wait for the current network change to finish.")
	}
	device, ok := nm.device(req.Interface)
	if !ok {
		return WiFiChange{}, refuse("wifi_unavailable", "NetworkManager no longer manages that Wi-Fi adapter.")
	}
	ap := dbus.ObjectPath(req.AP)
	aps, _ := nmRead[[]dbus.ObjectPath](nm, device, nmWireless, "AccessPoints")
	if !slices.Contains(aps, ap) {
		return WiFiChange{}, refuse("network_disappeared", "The selected network is out of reach. Look again.")
	}
	found, ok := nm.accessPoint(ap, req.Interface)
	if !ok || found.Name != req.Name || found.Security != req.Security || found.Security == "unsupported" {
		return WiFiChange{}, refuse("network_changed", "The selected network changed. Look again before joining.")
	}
	if req.Profile != "" {
		profile, zone := nm.profileFor(device, found)
		if profile != req.Profile || zone != req.Zone {
			return WiFiChange{}, refuse("profile_changed", "The saved connection changed. Select it again.")
		}
	}
	previous, ok := nm.wifiBaseline(device, req.Interface)
	if !ok {
		return WiFiChange{}, refuse("wifi_unavailable", "The previous connection could not be read.")
	}
	w := &wifiTrial{WiFiChange: WiFiChange{ActionID: req.ActionID, Interface: req.Interface, Name: req.Name, Zone: req.Zone,
		Deadline: m.now().Add(wifiWindow), Result: "recovering"}, device: device, previous: previous, security: req.Security, ap: ap, owner: nm.owner}
	if req.Security == "open" {
		w.bssid, ok = nmRead[string](nm, ap, nmAP, "HwAddress")
		if !ok || w.bssid == "" {
			return WiFiChange{}, refuse("network_changed", "The selected access point could not be identified.")
		}
	}
	signals, err := nm.watch(ctx, device)
	if err != nil {
		return WiFiChange{}, refuse("wifi_unavailable", "Wi-Fi state changes could not be observed.")
	}
	if !m.peerSupports(ctx, req.Interface, req.Zone) {
		return WiFiChange{}, refuse("reachability_unavailable", "Verifier support ended before the switch began.")
	}
	// A volatile new profile disappears on deactivation. Do not use the flag that deletes all new
	// profiles, since another component can add an unrelated connection while this change waits.
	if nm.manager("CheckpointCreate", []dbus.ObjectPath{device}, uint32(wifiWindow/time.Second), uint32(0)).Store(&w.checkpoint) != nil {
		return WiFiChange{}, refuse("checkpoint_failed", "No rollback timer could be started. Nothing was changed.")
	}
	m.wifi = w
	if req.Profile == "" {
		var result map[string]dbus.Variant
		w.created = true
		err = nm.manager("AddAndActivateConnection2", wifiProfile(req), device, ap,
			map[string]dbus.Variant{"persist": dbus.MakeVariant("volatile")}).Store(&w.profile, &w.active, &result)
	} else {
		w.profile = dbus.ObjectPath(req.Profile)
		err = nm.manager("ActivateConnection", w.profile, device, ap).Store(&w.active)
	}
	if err == nil {
		err = nm.waitWiFi(w, signals)
		if err == nil {
			matches, known := m.trialPolicy(ctx, w)
			if known && !matches {
				err = refuse("wifi_policy_mismatch", "The selected adapter does not match the required firewall zone.")
			} else if !known {
				err = refuse("wifi_state_unverified", "The selected adapter's network firewall could not be verified.")
			}
		}
	}
	if err == nil {
		err = ctx.Err()
	}
	if err != nil {
		rollback, stop := context.WithTimeout(context.WithoutCancel(ctx), 5*time.Second)
		defer stop()
		nm.ctx = rollback
		var why string
		if r, ok := err.(*Refusal); ok {
			why = r.Reason
		} else {
			why = "wifi_state_unverified"
		}
		// A failed join is different from uncertain readback of a healthy trial.
		// Ask the daemon that created the checkpoint even if the caller cancelled.
		_ = nm.manager("CheckpointRollback", w.checkpoint).Err
		m.refreshWiFi(nm)
		return w.WiFiChange, refuse(why, "Wi-Fi could not connect. Check Connections for recovery before retrying.")
	}
	w.Result = "pending_confirmation"
	w.CanKeep = m.peerVerified(ctx, w)
	return w.WiFiChange, nil
}

func (nm nmWiFi) waitWiFi(w *wifiTrial, signals <-chan *dbus.Signal) error {
	ticker := time.NewTicker(350 * time.Millisecond)
	defer ticker.Stop()
	for {
		// Drain queued events before evaluating a snapshot. FAILED can disappear between reads.
		select {
		case signal := <-signals:
			if err := wifiStateError(signal); err != nil {
				return err
			}
			continue
		default:
		}
		if address, known := nm.trialAddress(w); known && address != "" {
			w.Address = address
			return nil
		} else if known {
			active, _, _ := nm.activeProfile(w.device)
			if active == w.active {
				return refuse("network_changed", "The active Wi-Fi identity or security does not match.")
			}
		}
		activeAP, apKnown := nmRead[dbus.ObjectPath](nm, w.device, nmWireless, "ActiveAccessPoint")
		points, ok := nmRead[[]dbus.ObjectPath](nm, w.device, nmWireless, "AccessPoints")
		deviceState, stateKnown := nmRead[uint32](nm, w.device, nmDevice, "State")
		if ok && apKnown && stateKnown && deviceState == 30 && !slices.Contains(points, w.ap) && activeAP == "/" {
			return refuse("network_disappeared", "The selected network disappeared during the join.")
		}
		select {
		case <-nm.ctx.Done():
			return refuse("wifi_state_unverified", "Wi-Fi could not be verified in time.")
		case signal := <-signals:
			if err := wifiStateError(signal); err != nil {
				return err
			}
		case <-ticker.C:
		}
	}
}

func wifiStateError(signal *dbus.Signal) error {
	if signal == nil {
		return refuse("wifi_unavailable", "Wi-Fi state observation stopped.")
	}
	if len(signal.Body) != 3 || signal.Body[0] != uint32(120) {
		return nil
	}
	switch signal.Body[2] {
	case uint32(7):
		return refuse("wrong_secret", "The network did not accept the password.")
	case uint32(5), uint32(15), uint32(16), uint32(17):
		return refuse("no_address", "The network did not give this box an address.")
	default:
		return refuse("activation_failed", "Wi-Fi could not connect.")
	}
}

func (m *Manager) KeepWiFi(ctx context.Context, actionID string) (WiFiChange, error) {
	ctx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	if !m.lockWithin(ctx, 2*time.Second) {
		return WiFiChange{}, refuse("change_pending", "Another network change is in progress.")
	}
	defer m.mu.Unlock()
	w := m.wifi
	if w == nil || w.ActionID != actionID || w.Result != "pending_confirmation" || !m.now().Before(w.Deadline) {
		return WiFiChange{}, refuse("no_pending_change", "This Wi-Fi change is no longer waiting for confirmation.")
	}
	nm, err := m.openWiFi(ctx)
	if err != nil {
		return WiFiChange{}, err
	}
	defer nm.close()
	m.refreshWiFi(nm)
	if w.Result != "pending_confirmation" || !m.now().Before(w.Deadline) {
		return WiFiChange{}, refuse("connection_changed", "The Wi-Fi trial is no longer active and protected.")
	}
	if !w.CanKeep {
		return WiFiChange{}, refuse("reachability_unverified", "A separate device has not been verified on the new Wi-Fi path.")
	}
	matches, policyKnown := m.trialPolicy(ctx, w)
	if address, known := nm.trialAddress(w); !known || address != w.Address || !policyKnown || !matches || !m.peerVerified(ctx, w) {
		return WiFiChange{}, refuse("connection_changed", "The connection could not be verified again. Check Connections for recovery.")
	}
	// Commit the network trial first. A failed save leaves the live network up only until disconnect.
	if nm.manager("CheckpointDestroy", w.checkpoint).Err != nil {
		return WiFiChange{}, refuse("confirm_failed", "Wi-Fi could not be confirmed. Check Connections for recovery.")
	}
	w.CanKeep = false
	if w.created {
		save := nm.call(ctx, w.profile, nmProfile+".Update2",
			nmSettings{}, uint32(1), map[string]dbus.Variant{})
		unsaved, read := nmRead[bool](nm, w.profile, nmProfile, "Unsaved")
		if save.Err != nil || !read || unsaved {
			w.Result = "connected_unsaved"
			w.keptResult = w.Result
			return w.WiFiChange, nil
		}
	}
	w.Result = "connected"
	w.keptResult = w.Result
	return w.WiFiChange, nil
}
