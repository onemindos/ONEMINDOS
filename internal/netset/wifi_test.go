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
	scan                   int64
	checked, active, saved bool
	fail                   string
}

func (f *wifiFixture) method(_ context.Context, path dbus.ObjectPath, method string, args ...any) *dbus.Call {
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
		if args[1] != uint32(120) || args[2] != uint32(0) {
			return &dbus.Call{Err: errors.New("unexpected checkpoint options")}
		}
		f.checked = true
		return out(testWiFiCheckpoint)
	case nmBus + ".CheckpointRollback":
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
		if f.fail == "interrupted" {
			return &dbus.Call{Err: context.Canceled}
		}
		f.active = true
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
	case nmProfile + ".GetSettings":
		return out(nmSettings{
			"connection":               {"zone": dbus.MakeVariant("home")},
			"802-11-wireless":          {"ssid": dbus.MakeVariant([]byte("Fixture Network"))},
			"802-11-wireless-security": {"key-mgmt": dbus.MakeVariant("wpa-psk")},
		})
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
			if f.active && f.fail == "gone" {
				return prop([]dbus.ObjectPath{})
			}
			return prop([]dbus.ObjectPath{testWiFiAP})
		case "Ssid":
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
			if f.active {
				return prop(testWiFiAP)
			}
			return prop(dbus.ObjectPath("/"))
		case "Checkpoints":
			if f.checked {
				return prop([]dbus.ObjectPath{testWiFiCheckpoint})
			}
			return prop([]dbus.ObjectPath{})
		case "ActiveConnection":
			if f.active {
				return prop(testWiFiActive)
			}
			return prop(dbus.ObjectPath("/"))
		case "Connection":
			return prop(testWiFiProfile)
		case "State":
			if path == testWiFiActive && f.fail == "" {
				return prop(uint32(2))
			}
			return prop(uint32(30))
		case "StateReason":
			return out(dbus.MakeVariantWithSignature([]any{uint32(120), uint32(7)}, dbus.ParseSignatureMust("(uu)")))
		case "Ip4Config":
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
	f := &wifiFixture{}
	m := &Manager{
		StatePath:     filepath.Join(t.TempDir(), "wired-state.json"),
		WiFiProtected: func(context.Context) bool { return true },
		wifiDial: func(ctx context.Context) (nmWiFi, error) {
			return nmWiFi{f.method, func() error { return nil }, ctx}, nil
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
		{"wrong", "wrong_secret"}, {"gone", "network_disappeared"}, {"interrupted", "activation_failed"},
	} {
		t.Run(tc.marker, func(t *testing.T) {
			m, f, req := newWiFiFixture(t)
			f.fail = tc.marker
			change, err := m.JoinWiFi(context.Background(), req)
			var refusal *Refusal
			if !errors.As(err, &refusal) || refusal.Reason != tc.reason || change.Result != "rolled_back" || f.active || f.checked || f.saved {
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
