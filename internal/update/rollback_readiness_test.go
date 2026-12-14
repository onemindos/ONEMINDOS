// SPDX-License-Identifier: Apache-2.0

package update

import (
	"context"
	"errors"
	"path"
	"path/filepath"
	"strings"
	"testing"

	"github.com/onemindos/onemindos/internal/heartbeat"
)

type rollbackTestInstaller func(context.Context, string) error

func (f rollbackTestInstaller) Install(ctx context.Context, bundle string) error {
	return f(ctx, bundle)
}

func TestUpdateFailureKeepsRollbackUntilSlotWrite(t *testing.T) {
	const previous = "0.0.9"
	const previousData = "20261210T010000Z_pre-update_0.0.9_to_0.1.0"
	for _, tc := range []struct {
		name         string
		arrange      func(*fixture, string)
		wantError    string
		wantCalls    []string
		keepRollback bool
	}{
		{
			name: "bundle rejected",
			arrange: func(f *fixture, target string) {
				f.write(filepath.Join("repo", path.Base(target)), "bundle 0.1.X")
			},
			wantError:    "sha256 mismatch",
			keepRollback: true,
		},
		{
			name: "backup failed",
			arrange: func(f *fixture, _ string) {
				f.eng.Snapshotter = &fakeSnap{c: f.calls, err: errors.New("backup unavailable")}
			},
			wantError:    "pre-update snapshot: backup unavailable",
			wantCalls:    []string{"snapshot 0.1.0->0.1.1"},
			keepRollback: true,
		},
		{
			name: "local snapshot failed",
			arrange: func(f *fixture, _ string) {
				f.cfg.RequireLocalSnapshot = true
				f.eng.Local = &fakeLocal{c: f.calls, err: errors.New("snapshot unavailable")}
			},
			wantError:    "local data snapshot: snapshot unavailable",
			wantCalls:    []string{"snapshot 0.1.0->0.1.1", "local 0.1.0->0.1.1"},
			keepRollback: true,
		},
		{
			name: "slot write failed",
			arrange: func(f *fixture, _ string) {
				rauc := &fakeRAUC{c: f.calls, err: errors.New("slot write failed")}
				f.eng.Installer = rollbackTestInstaller(func(ctx context.Context, bundle string) error {
					st := f.status()
					if st.PreviousVersion != "" || st.PreviousData != "" {
						f.t.Error("rollback record still persisted when RAUC started")
					}
					return rauc.Install(ctx, bundle)
				})
			},
			wantError: "slot write failed",
			wantCalls: []string{"snapshot 0.1.0->0.1.1", "install onemind-vm-0.1.1.raucb"},
		},
	} {
		t.Run(tc.name, func(t *testing.T) {
			f := newFixture(t, ChannelSecurity, "window = any\n")
			st := f.status()
			st.State, st.CurrentVersion = heartbeat.UpdateCommitted, curVersion
			st.PreviousVersion, st.PreviousData = previous, previousData
			if err := st.Save(f.cfg); err != nil {
				t.Fatal(err)
			}
			target := f.add("vm", "0.1.1", true)
			f.publish(0)
			tc.arrange(f, target)
			if _, err := f.run(ModeScheduled); err == nil || !strings.Contains(err.Error(), tc.wantError) {
				t.Fatalf("error = %v, want %q", err, tc.wantError)
			}
			wantCalls(t, f.calls, tc.wantCalls...)
			wantVersion, wantData := "", ""
			if tc.keepRollback {
				wantVersion, wantData = previous, previousData
			}
			st = f.status()
			if st.State != heartbeat.UpdateError || st.PreviousVersion != wantVersion || st.PreviousData != wantData {
				t.Fatalf("state = %q, previous version = %q, previous data = %q; want error, %q, %q",
					st.State, st.PreviousVersion, st.PreviousData, wantVersion, wantData)
			}
		})
	}
}
