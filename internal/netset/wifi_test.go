// SPDX-License-Identifier: Apache-2.0

package netset

import (
	"context"
	"errors"
	"path/filepath"
	"testing"
	"time"

	"github.com/godbus/dbus/v5"
)

const (
	testWiFiDev        dbus.ObjectPath = "/org/freedesktop/NetworkManager/Devices/3"
	testWiFiAP         dbus.ObjectPath = "/org/freedesktop/NetworkManager/AccessPoint/7"
	testWiFiActive     dbus.ObjectPath = "/org/freedesktop/NetworkManager/ActiveConnection/1"
	testWiFiIP         dbus.ObjectPath = "/org/freedesktop/NetworkManager/IP4Config/2"
	testWiFiProfile    dbus.ObjectPath = "/org/freedesktop/NetworkManager/Settings/4"
	testWiFiCheckpoint dbus.ObjectPath = "/org/freedesktop/NetworkManager/Checkpoint/1"
)

type wifiFixture struct {
	rollbacks              int
	rollbackContextValid   bool
	rollbackUnavailable    bool
	previousActive         bool
	previousMissing        bool
	previousLookalike      bool
	replacementAdapter     bool
	cancel                 context.CancelFunc
	checkpointReadUnknown  bool
	scan                   int64
	checked, active, saved bool
	fail                   string
	signals                chan *dbus.Signal
	apUnknown              bool
	checkpointCalls        int
	owner                  string
}

func (f *wifiFixture) method(ctx context.Context, path dbus.ObjectPath, method string, args ...any) *dbus.Call {
	out := func(values ...any) *dbus.Call { return &dbus.Call{Body: values} }
	prop := func(value any) *dbus.Call { return out(dbus.MakeVariant(value)) }
	switch method {
	case nmBus + ".GetDevices":
		return out([]dbus.ObjectPath{testWiFiDev})
	case nmWireless + ".RequestScan":
		f.scan++
		return out()
	case nmBus + ".GetDeviceByIpIface":
		return out(testWiFiDev)
	case nmBus + ".CheckpointCreate":
		f.checkpointCalls++
		if args[1] != uint32(120) || args[2] != uint32(0) {
			return &dbus.Call{Err: errors.New("unexpected checkpoint options")}
		}
		f.checked = true
		return out(testWiFiCheckpoint)
	case nmBus + ".CheckpointRollback":
		f.rollbacks++
		deadline, bounded := ctx.Deadline()
		f.rollbackContextValid = ctx.Err() == nil && bounded && time.Until(deadline) <= 5*time.Second
		if f.rollbackUnavailable {
			return &dbus.Call{Err: errors.New("rollback unavailable")}
		}
		f.active, f.checked = false, false
		return out(map[string]uint32{string(testWiFiDev): 0})
	case nmBus + ".CheckpointDestroy":
		f.checked = false
		return out()
	case nmBus + ".AddAndActivateConnection2":
		opts := args[3].(map[string]dbus.Variant)
		settings := args[0].(nmSettings)
		if !f.checked || opts["persist"].Value() != "volatile" || settings["connection"]["zone"].Value() != "home" {
			return &dbus.Call{Err: errors.New("activation must be protected and volatile")}
		}
		if f.fail == "cancelled" {
			f.cancel()
			return &dbus.Call{Err: ctx.Err()}
		}
		if f.fail == "activation" {
			return &dbus.Call{Err: errors.New("activation rejected")}
		}
		if f.fail == "stream" {
			close(f.signals)
		}
		if f.fail == "interrupted" {
			return &dbus.Call{Err: context.Canceled}
		}
		f.active = true
		if f.fail == "wrong" {
			f.signals <- &dbus.Signal{Body: []any{uint32(120), uint32(60), uint32(7)}}
		}
		return out(testWiFiProfile, testWiFiActive, map[string]dbus.Variant{})
	case nmBus + ".ActivateConnection":
		f.active = true
		return out(testWiFiActive)
	case nmProfile + ".Update2":
		if f.checked || !f.active || path != testWiFiProfile {
			return &dbus.Call{Err: errors.New("invalid save")}
		}
		f.saved = true
		return out(map[string]dbus.Variant{})
	case nmProfile + ".GetSettings", nmDevice + ".GetAppliedConnection":
		settings := nmSettings{
			"connection":               {"zone": dbus.MakeVariant("home"), "uuid": dbus.MakeVariant("00000000-0000-4000-8000-000000000001")},
			"802-11-wireless":          {"ssid": dbus.MakeVariant([]byte("Fixture Network"))},
			"802-11-wireless-security": {"key-mgmt": dbus.MakeVariant("wpa-psk"), "proto": dbus.MakeVariant([]string{"rsn"})},
		}
		if method == nmDevice+".GetAppliedConnection" {
			return out(settings, uint64(1))
		}
		return out(settings)
	case "org.freedesktop.DBus.Properties.Get":
		switch args[1] {
		case "LastScan":
			return prop(f.scan)
		case "DeviceType":
			return prop(uint32(2))
		case "Managed":
			return prop(true)
		case "Interface":
			return prop("wlan-fixture")
		case "AccessPoints":
			if f.active && (f.fail == "roam" || f.fail == "lookalike") {
				return prop([]dbus.ObjectPath{testWiFiAP + "0"})
			}
			if f.active && f.fail == "gone" {
				return prop([]dbus.ObjectPath{})
			}
			return prop([]dbus.ObjectPath{testWiFiAP})
		case "Uuid":
			return prop("00000000-0000-4000-8000-000000000001")
		case "PermHwAddress":
			if f.replacementAdapter {
				return prop("02:00:00:00:00:04")
			}
			return prop("02:00:00:00:00:03")
		case "HwAddress":
			if f.previousLookalike && !f.active {
				return prop("02:00:00:00:00:02")
			}
			return prop("02:00:00:00:00:01")
		case "Ssid":
			if f.fail == "lookalike" && path == testWiFiAP+"0" {
				return prop([]byte("Other Network"))
			}
			return prop([]byte("Fixture Network"))
		case "Flags":
			return prop(uint32(1))
		case "WpaFlags":
			return prop(uint32(0))
		case "RsnFlags":
			return prop(uint32(0x100))
		case "Strength":
			return prop(byte(85))
		case "AvailableConnections":
			if f.saved {
				return prop([]dbus.ObjectPath{testWiFiProfile})
			}
			return prop([]dbus.ObjectPath{})
		case "ActiveAccessPoint":
			if f.previousActive && !f.active && !f.previousMissing {
				return prop(testWiFiAP)
			}
			if f.apUnknown {
				return &dbus.Call{Err: errors.New("unavailable")}
			}
			if f.active && (f.fail == "roam" || f.fail == "lookalike") {
				return prop(testWiFiAP + "0")
			}
			if f.active && f.fail != "gone" {
				return prop(testWiFiAP)
			}
			return prop(dbus.ObjectPath("/"))
		case "Checkpoints":
			if f.checkpointReadUnknown {
				return &dbus.Call{Err: errors.New("service read unavailable")}
			}
			if f.checked {
				return prop([]dbus.ObjectPath{testWiFiCheckpoint})
			}
			return prop([]dbus.ObjectPath{})
		case "ActiveConnection":
			if f.active || f.previousActive {
				return prop(testWiFiActive)
			}
			return prop(dbus.ObjectPath("/"))
		case "Connection":
			return prop(testWiFiProfile)
		case "State":
			if f.previousActive && !f.active {
				if path == testWiFiActive {
					return prop(uint32(2))
				}
				return prop(uint32(100))
			}
			if path == testWiFiActive && (f.fail == "no-dhcp" || f.fail == "" || f.fail == "roam" || f.fail == "lookalike") {
				return prop(uint32(2))
			}
			if path == testWiFiActive && f.fail == "gone" {
				return prop(uint32(1))
			}
			return prop(uint32(30))
		case "StateReason":
			return out(dbus.MakeVariantWithSignature([]any{uint32(120), uint32(7)}, dbus.ParseSignatureMust("(uu)")))
		case "Ip4Config":
			if f.fail == "no-dhcp" {
				return prop(dbus.ObjectPath("/"))
			}
			return prop(testWiFiIP)
		case "AddressData":
			return prop([]map[string]dbus.Variant{{"address": dbus.MakeVariant("192.0.2.31")}})
		case "Unsaved":
			return prop(!f.saved)
		}
	}
	return &dbus.Call{Err: errors.New("unexpected fixture call")}
}

func newWiFiFixture(t *testing.T) (*Manager, *wifiFixture, WiFiRequest) {
	t.Helper()
	f := &wifiFixture{signals: make(chan *dbus.Signal, 4)}
	m := &Manager{
		StatePath:        filepath.Join(t.TempDir(), "wired-state.json"),
		WiFiProtected:    func(context.Context) bool { return true },
		WiFiPolicy:       func(context.Context, string, string) (bool, bool) { return true, true },
		WiFiPeerSupports: func(context.Context, string, string) bool { return true },
		WiFiPeerVerified: func(context.Context, WiFiChange) bool { return true },
		wifiDial: func(ctx context.Context) (nmWiFi, error) {
			return nmWiFi{owner: f.owner, call: f.method, close: func() error { return nil }, ctx: ctx,
				watch: func(context.Context, dbus.ObjectPath) (<-chan *dbus.Signal, error) {
					return f.signals, nil
				},
			}, nil
		},
	}
	req := WiFiRequest{ActionID: "act-1", WiFiNetwork: WiFiNetwork{
		Interface: "wlan-fixture", AP: string(testWiFiAP), Name: "Fixture Network", Security: "wpa-psk", Zone: "home",
	}, Password: "synthetic-fixture"}
	return m, f, req
}

func TestWiFiTrialReadbackAndReconnect(t *testing.T) {
	m, f, req := newWiFiFixture(t)
	ctx := context.Background()
	view := m.WiFi(ctx, true)
	if f.scan != 1 || view.ScanFresh == nil || !*view.ScanFresh || !view.CanJoin || len(view.Networks) != 1 || view.Networks[0].Name != req.Name {
		t.Fatalf("unexpected discovery: %+v", view)
	}
	first, err := m.JoinWiFi(ctx, req)
	if err != nil || first.Result != "pending_confirmation" || first.Address != "192.0.2.31" || f.saved {
		t.Fatalf("unexpected trial: %+v %v", first, err)
	}
	if _, err := m.KeepWiFi(ctx, "another-action"); err == nil || !f.checked {
		t.Fatal("a different action kept the trial")
	}
	kept, err := m.KeepWiFi(ctx, req.ActionID)
	if err != nil || kept.Result != "connected" || !f.saved || f.checked {
		t.Fatalf("unexpected keep: %+v %v", kept, err)
	}
	f.active = false
	req.ActionID, req.Profile, req.Password = "act-2", string(testWiFiProfile), ""
	if _, err := m.JoinWiFi(ctx, req); err != nil {
		t.Fatalf("reconnect: %v", err)
	}
}

func TestWiFiFailureAndTimerReadback(t *testing.T) {
	for _, tc := range []struct{ marker, reason string }{
		{"wrong", "wrong_secret"}, {"lookalike", "network_changed"}, {"gone", "network_disappeared"}, {"interrupted", "wifi_state_unverified"}, {"activation", "wifi_state_unverified"},
		{"stream", "wifi_unavailable"}, {"no-dhcp", "wifi_state_unverified"}, {"cancelled", "wifi_state_unverified"},
	} {
		t.Run(tc.marker, func(t *testing.T) {
			m, f, req := newWiFiFixture(t)
			f.fail = tc.marker
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			f.cancel = cancel
			if tc.marker == "no-dhcp" {
				// Let the simulated activation reach its deadline without waiting 30 wall-clock seconds.
				timed, stop := context.WithTimeout(ctx, 20*time.Millisecond)
				defer stop()
				ctx = timed
			}
			change, err := m.JoinWiFi(ctx, req)
			var refusal *Refusal
			if !errors.As(err, &refusal) || refusal.Reason != tc.reason || change.Result != "rolled_back" || f.active || f.checked || f.saved ||
				f.rollbacks != 1 || !f.rollbackContextValid {
				t.Fatalf("unexpected recovery: %+v %v", change, err)
			}
		})
	}
	m, f, req := newWiFiFixture(t)
	ctx := context.Background()
	if _, err := m.JoinWiFi(ctx, req); err != nil {
		t.Fatal(err)
	}
	m.Now = func() time.Time { return time.Now().Add(wifiWindow) }
	f.checked, f.active = false, false // the simulated daemon expired its own checkpoint
	if _, err := m.KeepWiFi(ctx, req.ActionID); err == nil {
		t.Fatal("an expired trial was kept")
	}
	if view := m.WiFi(ctx, false); view.Change == nil || view.Change.Result != "rolled_back" {
		t.Fatalf("rollback was not read back: %+v", view.Change)
	}
}

func TestWiFiDoesNotActivateWithoutAwayFirewall(t *testing.T) {
	m, f, req := newWiFiFixture(t)
	m.WiFiProtected = func(context.Context) bool { return false }
	view := m.WiFi(context.Background(), false)
	if !view.Available || view.CanJoin {
		t.Fatalf("unexpected availability: %+v", view)
	}
	_, err := m.JoinWiFi(context.Background(), req)
	var refusal *Refusal
	if !errors.As(err, &refusal) || refusal.Reason != "firewall_unavailable" || f.active || f.checked {
		t.Fatalf("firewall refusal failed: %v", err)
	}
}

func TestWiFiAcceptsAuthenticatedRoam(t *testing.T) {
	m, f, req := newWiFiFixture(t)
	f.fail = "roam"
	change, err := m.JoinWiFi(context.Background(), req)
	if err != nil || change.Result != "pending_confirmation" {
		t.Fatalf("same-network roam refused: %+v %v", change, err)
	}
}

func TestWiFiBlocksUnverifiedJoinAndReconnect(t *testing.T) {
	m, f, req := newWiFiFixture(t)
	m.WiFiPeerVerified = nil
	for _, saved := range []bool{false, true} {
		f.saved = saved
		if saved {
			req.Profile, req.Password = string(testWiFiProfile), ""
		}
		if view := m.WiFi(context.Background(), false); view.CanJoin || len(view.Networks) != 1 {
			t.Errorf("discovery or refusal incorrect: %+v", view)
		}
		_, err := m.JoinWiFi(context.Background(), req)
		var refusal *Refusal
		if !errors.As(err, &refusal) || refusal.Reason != "reachability_unavailable" || f.checkpointCalls != 0 || f.checked || f.active {
			t.Errorf("unverified peer started a switch (saved=%v)", saved)
		}
	}

}

func TestWiFiRollsBackPolicyMismatch(t *testing.T) {
	m, f, req := newWiFiFixture(t)
	m.WiFiPolicy = func(context.Context, string, string) (bool, bool) { return false, true }
	_, err := m.JoinWiFi(context.Background(), req)
	if err == nil || f.checked || f.active {
		t.Fatalf("mismatched policy remained active: %v", err)
	}
}

func TestWiFiStopsOfferingKeepOnLinkLoss(t *testing.T) {
	m, f, req := newWiFiFixture(t)
	if _, err := m.JoinWiFi(context.Background(), req); err != nil {
		t.Fatal(err)
	}
	f.active = false
	view := m.WiFi(context.Background(), false)
	if view.Change == nil || view.Change.CanKeep || view.Change.Result != "recovering" || f.checked {
		t.Fatalf("lost link still appeared confirmable: %+v", view.Change)
	}
	view = m.WiFi(context.Background(), false)
	if view.Change == nil || view.Change.Result != "rolled_back" {
		t.Fatalf("previous state not observed: %+v", view.Change)
	}
}

func TestWiFiNeverUsesCheckpointFromAnotherDaemon(t *testing.T) {
	m, f, req := newWiFiFixture(t)
	if _, err := m.JoinWiFi(context.Background(), req); err != nil {
		t.Fatal(err)
	}
	f.owner = "restarted"
	if _, err := m.KeepWiFi(context.Background(), req.ActionID); err == nil || !f.checked {
		t.Fatal("used a checkpoint belonging to a different daemon")
	}
	if view := m.WiFi(context.Background(), false); view.Change == nil || view.Change.Result != "recovery_unverified" {
		t.Fatalf("daemon restart did not invalidate readback: %+v", view.Change)
	}
}

func TestWiFiRequiresExactZoneAndObservesTransientReadback(t *testing.T) {
	m, f, req := newWiFiFixture(t)
	supported := true
	m.WiFiPeerSupports = func(_ context.Context, iface, zone string) bool {
		return supported && iface == req.Interface && zone == "home"
	}
	away := req
	away.Zone = "away"
	if _, err := m.JoinWiFi(context.Background(), away); err == nil || f.checkpointCalls != 0 {
		t.Fatal("wrong-zone trial began")
	}
	if _, err := m.JoinWiFi(context.Background(), req); err != nil {
		t.Fatal(err)
	}
	f.checkpointReadUnknown = true
	if view := m.WiFi(context.Background(), false); view.Change.Result != "observing" || view.Change.CanKeep || !f.checked {
		t.Fatalf("ambiguous service read mishandled: %+v", view.Change)
	}
	f.checkpointReadUnknown = false
	f.apUnknown = true
	if view := m.WiFi(context.Background(), false); view.Change.Result != "observing" || view.Change.CanKeep || !f.checked {
		t.Fatalf("ambiguous AP read mishandled: %+v", view.Change)
	}
	f.apUnknown = false
	m.WiFiPolicy = func(context.Context, string, string) (bool, bool) { return false, false }
	if view := m.WiFi(context.Background(), false); view.Change.Result != "observing" || !f.checked {
		t.Fatalf("ambiguous policy read mishandled: %+v", view.Change)
	}
	m.WiFiPolicy = func(context.Context, string, string) (bool, bool) { return true, true }
	supported = false
	if view := m.WiFi(context.Background(), false); view.Change.Result != "pending_confirmation" || view.Change.CanKeep || !f.checked {
		t.Fatalf("lost verifier mishandled: %+v", view.Change)
	}
	supported = true
	if view := m.WiFi(context.Background(), false); !view.Change.CanKeep || !f.checked {
		t.Fatalf("trial did not recover: %+v", view.Change)
	}
}

func TestWiFiOrphanCheckpointBlocksSwitchAfterHostRestart(t *testing.T) {
	m, f, req := newWiFiFixture(t)
	if _, err := m.JoinWiFi(context.Background(), req); err != nil {
		t.Fatal(err)
	}
	m.wifi = nil
	if view := m.WiFi(context.Background(), false); !view.RecoveryPending || view.CanJoin {
		t.Fatalf("orphan checkpoint was not reported: %+v", view)
	}
	req.ActionID = "act-after-restart"
	if _, err := m.JoinWiFi(context.Background(), req); err == nil || f.checkpointCalls != 1 || !f.checked {
		t.Fatal("restart allowed the existing checkpoint to be replaced")
	}
}

func TestWiFiFailedInitialPolicyRequestsRollbackButKeepsFallback(t *testing.T) {
	m, f, req := newWiFiFixture(t)
	f.rollbackUnavailable = true
	m.WiFiPolicy = func(context.Context, string, string) (bool, bool) { return false, false }
	change, err := m.JoinWiFi(context.Background(), req)
	var refusal *Refusal
	if !errors.As(err, &refusal) || refusal.Reason != "wifi_state_unverified" ||
		change.Result != "recovering" || f.rollbacks != 1 || !f.rollbackContextValid || !f.checked {
		t.Fatalf("fallback checkpoint or recovery report incorrect: %+v %v", change, err)
	}
}

func TestWiFiRecoveryRequiresPreviousLiveIdentityAndZone(t *testing.T) {
	m, f, req := newWiFiFixture(t)
	f.previousActive = true
	if _, err := m.JoinWiFi(context.Background(), req); err != nil {
		t.Fatal(err)
	}
	f.owner, f.active, f.checked = "daemon-restarted", false, false
	f.previousMissing = true
	ctx := context.Background()
	if view := m.WiFi(ctx, false); view.Change.Result != "recovery_unverified" || view.CanJoin {
		t.Fatalf("missing previous AP cleared recovery: %+v", view)
	}
	req.ActionID = "act-after-restart"
	if _, err := m.JoinWiFi(ctx, req); err == nil || f.checkpointCalls != 1 {
		t.Fatal("unverified recovery allowed another trial")
	}
	f.previousMissing = false
	f.previousLookalike = true
	if view := m.WiFi(ctx, false); view.Change.Result != "recovery_unverified" {
		t.Fatalf("lookalike AP cleared recovery: %+v", view)
	}
	f.previousLookalike = false
	f.replacementAdapter = true
	if view := m.WiFi(ctx, false); view.Change.Result != "recovery_unverified" {
		t.Fatalf("replacement adapter cleared recovery: %+v", view)
	}
	f.replacementAdapter = false
	m.WiFiPolicy = func(context.Context, string, string) (bool, bool) { return false, true }
	if view := m.WiFi(ctx, false); view.Change.Result != "recovery_unverified" {
		t.Fatalf("wrong zone cleared recovery: %+v", view)
	}
	m.WiFiPolicy = func(_ context.Context, iface, zone string) (bool, bool) {
		return iface == req.Interface && zone == "home", true
	}
	if view := m.WiFi(ctx, false); view.Change.Result != "previous_verified" || view.Change.CanKeep {
		t.Fatalf("fresh baseline did not clear the block: %+v", view)
	}
}
