// SPDX-License-Identifier: Apache-2.0

package netview

import (
	"context"
	"errors"
	"reflect"
	"strings"
	"testing"
)

func nmcli(devices string, zones map[string]string) func(context.Context, string, ...string) ([]byte, error) {
	return func(_ context.Context, name string, args ...string) ([]byte, error) {
		if name != "nmcli" {
			return nil, errors.New("unexpected program " + name)
		}
		if args[len(args)-1] == "status" {
			if devices == "" {
				return nil, errors.New("NetworkManager is not running")
			}
			return []byte(devices), nil
		}
		if z, ok := zones[args[len(args)-1]]; ok && strings.Join(args[:len(args)-1], " ") == "-g connection.zone connection show uuid" {
			return []byte(z + "\n"), nil
		}
		return nil, errors.New("no such connection")
	}
}

func TestMarks(t *testing.T) {
	devices := "eth0:connected:u-none\nwlan0:connected:u-away\nenp3s0:connected:u-home\neth1:connected:u-odd\neth2:connected:u-gone\n" +
		"eth3:connecting (getting IP configuration):u-home\nlo:connected (externally):u-lo\neth4:disconnected:\ncni0:unmanaged:\n"
	got := Marks(context.Background(), nmcli(devices, map[string]string{"u-none": "", "u-away": "away", "u-home": "home", "u-odd": "Away "}))
	want := map[string]Mark{
		"eth0": {Zone: ZoneHome}, "wlan0": {Zone: ZoneAway}, "enp3s0": {Zone: ZoneHome},
		"eth1": {Zone: ZoneAway, Unread: true}, // a word nobody defined is not home
		"eth2": {Zone: ZoneAway, Unread: true}, // a mark that cannot be read is not home
	}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("got %+v\nwant %+v", got, want)
	}
	if Marks(context.Background(), nmcli("", nil)) != nil {
		t.Fatal("no NetworkManager: nothing is said about home or away")
	}
}

func TestSetHome(t *testing.T) {
	view := func() View {
		v, err := fixture().Collect()
		if err != nil {
			t.Fatal(err)
		}
		return v
	}
	zoneDoors := func(v View) map[string][2]string {
		out := map[string][2]string{}
		for _, i := range v.Interfaces {
			out[i.Name] = [2]string{i.Zone, i.Doors}
		}
		return out
	}
	v := view()
	v.SetHome(map[string]Mark{"eth0": {Zone: ZoneHome}, "wlan0": {Zone: ZoneAway, Unread: true}}, []string{"eth0"}, true)
	want := map[string][2]string{"eth0": {"home", "open"}, "wlan0": {"away", "closed"}, "lo": {"", ""}, "cni0": {"", ""}}
	if got := zoneDoors(v); !reflect.DeepEqual(got, want) {
		t.Fatalf("got %v want %v", got, want)
	}
	if !v.Interfaces[3].ZoneUnread {
		t.Fatal("the reason is passed on")
	}
	v = view() // nothing connected: the cards are closed, and nobody is told they are home or away
	v.SetHome(map[string]Mark{}, nil, true)
	want = map[string][2]string{"eth0": {"", "closed"}, "wlan0": {"", "closed"}, "lo": {"", ""}, "cni0": {"", ""}}
	if got := zoneDoors(v); !reflect.DeepEqual(got, want) {
		t.Fatalf("got %v want %v", got, want)
	}
	v = view() // a networkd image: exactly the answer of before
	v.SetHome(nil, nil, false)
	if !reflect.DeepEqual(v, view()) {
		t.Fatalf("a networkd image says nothing about home, away or doors: %+v", v.Interfaces)
	}
}
