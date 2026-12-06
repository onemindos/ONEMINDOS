// SPDX-License-Identifier: Apache-2.0

package backup

import (
	"bytes"
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"time"

	"golang.org/x/sys/unix"
)

// Live paths come from the recovery profile (recoveryprofile.go). These two
// are the same on every install: k3s always writes its node password here, and
// the boot guards of both installs look for the same checking file.
const (
	restoreNodePassword = "/etc/rancher/node/password"
	restoreChecking     = "/run/onemind-box-restore-checking"
)

var restoreRole = regexp.MustCompile(`^app_[a-z0-9_]{1,58}$`)
var restorePassword = regexp.MustCompile(`^[a-f0-9]{48}$`)
var restoreVolumeName = regexp.MustCompile(`^[a-z0-9][a-z0-9.-]{0,252}$`)

type restoreDatabase struct {
	App  string
	Name string
	Dump string
}

func restoreCommand(ctx context.Context, input io.Reader, binary string, args ...string) ([]byte, error) {
	cmd := exec.CommandContext(ctx, binary, args...)
	cmd.Stdin = input
	return cmd.Output()
}

func restoreSystemctl(ctx context.Context, args ...string) error {
	if _, err := restoreCommand(ctx, nil, "/usr/bin/systemctl", args...); err != nil {
		return fmt.Errorf("systemctl %s: %w", strings.Join(args, " "), err)
	}
	return nil
}

func restoreKube(ctx context.Context, input io.Reader, args ...string) ([]byte, error) {
	return restoreCommand(ctx, input, "/usr/local/bin/k3s", append([]string{"kubectl"}, args...)...)
}

func restorePostgres(ctx context.Context, input io.Reader, args ...string) ([]byte, error) {
	return restoreKube(ctx, input, append([]string{"-n", "onemind-db", "exec", "-i", "postgres-0", "-c", "postgres", "--"}, args...)...)
}

// Ready from the restored StatefulSet is historical. Probe the running server
// from inside the container and keep a stopped or hung exec within the deadline.
func waitForRecoveryPostgres(ctx context.Context, delay time.Duration, probe func(context.Context) ([]byte, error)) error {
	tick := time.NewTicker(delay)
	defer tick.Stop()
	for ctx.Err() == nil {
		attempt, cancel := context.WithTimeout(ctx, 5*time.Second)
		out, err := probe(attempt)
		cancel()
		if ctx.Err() == nil && err == nil && bytes.Equal(bytes.TrimSpace(out), []byte("1")) {
			return nil
		}
		select {
		case <-ctx.Done():
		case <-tick.C:
		}
	}
	return fmt.Errorf("the restored shared PostgreSQL did not accept a query: %w", ctx.Err())
}

func recoveryPostgresQuery(ctx context.Context) ([]byte, error) {
	// PostgreSQL's container temporarily starts a socket-only server during
	// initdb. The platform's running server also accepts TCP connections.
	return restorePostgres(ctx, nil, "psql", "-X", "-qAt", "-U", "postgres", "-d", "postgres",
		"-c", "SELECT 1 WHERE current_setting('listen_addresses') <> ''")
}

func recoveryNodePassword(stage string) (string, error) {
	path := filepath.Join(stage, "k3s", restoreNodePassword)
	missing := errors.New("the backup needs a private k3s node password for exact restore")
	if err := safeParent(path); err != nil {
		return "", missing
	}
	st, err := os.Lstat(path)
	if err != nil || !st.Mode().IsRegular() || st.Size() == 0 || st.Mode().Perm()&0o077 != 0 {
		return "", missing
	}
	return path, nil
}

func recoverySQLite(ctx context.Context, db, query string) (string, error) {
	if err := safeParent(db); err != nil {
		return "", err
	}
	if st, err := os.Lstat(db); err != nil || !st.Mode().IsRegular() {
		return "", errors.New("the recovery profile's SQLite database is missing")
	}
	out, err := restoreCommand(ctx, nil, "/usr/bin/sqlite3", "-readonly", db, query)
	return strings.TrimSpace(string(out)), err
}

func stopRecoveryServices(ctx context.Context, prof recoveryProfile) error {
	return restoreSystemctl(ctx, append([]string{"stop"}, prof.Stop...)...)
}

func startRecoveryServices(ctx context.Context, prof recoveryProfile) error {
	return restoreSystemctl(ctx, append([]string{"start"}, prof.Start...)...)
}

// prepareExactInstall maps only paths the recovery profile owns. Records in a
// repository never choose a destination outside these roots. Staged copies
// keep the paths they had on the source box; only destinations are live.
func prepareExactInstall(ctx context.Context, prof recoveryProfile, stage string, point BoxRecoveryPoint, index RecoveryIndex, generation int) ([]recoveryReplacement, []restoreDatabase, error) {
	system := func(dest string) string { return filepath.Join(stage, "system", dest) }
	k3s := func(dest string) string { return filepath.Join(stage, "k3s", dest) }
	sysHooks := system(prof.AgentState + "/staging/system")
	k3sHooks := k3s(prof.AgentState + "/staging/k3s")
	gatewayDB := filepath.Join(sysHooks, "gateway.db")
	k3sDB := filepath.Join(k3sHooks, "state.db")
	// The restored datastore holds the original kubelet password hash. A
	// backup with no matching file cannot be activated on a fresh machine.
	password, err := recoveryNodePassword(stage)
	if err != nil {
		return nil, nil, err
	}
	nodes, err := recoverySQLite(ctx, k3sDB, "SELECT substr(name, length('/registry/minions/')+1) FROM kine WHERE name LIKE '/registry/minions/%' GROUP BY name HAVING deleted=0 AND id=max(id);")
	if err != nil {
		return nil, nil, errors.New("could not read the backed-up Kubernetes node from the backup")
	}
	hostname, err := os.Hostname()
	if err != nil {
		return nil, nil, errors.New("could not read this machine's host name")
	}
	// The replacement takes the backed-up box's name and k3s node (recoveryname.go) instead of having to match it.
	if _, err := adoptRecoveryName(prof, filepath.Join(stage, "system"), nodes, hostname); err != nil {
		return nil, nil, err
	}
	installed, err := recoverySQLite(ctx, prof.live(prof.GatewayDB), "SELECT count(*) FROM app_states WHERE status='installed';")
	if err != nil || installed != "0" {
		return nil, nil, errors.New("whole-box recovery requires a clean installation with no installed apps")
	}
	oldApps, err := recoverySQLite(ctx, gatewayDB, "SELECT app_id FROM app_states WHERE status='installed' ORDER BY app_id;")
	if err != nil {
		return nil, nil, errors.New("could not verify the set of installed apps in the backup")
	}
	for _, path := range []string{prof.AgentConf, prof.Custodians[0] + "/secrets.key", prof.deviceKey()} {
		file := system(path)
		st, err := os.Lstat(file)
		if err != nil || !st.Mode().IsRegular() || st.Size() == 0 {
			return nil, nil, fmt.Errorf("backup is missing required identity file %s", path)
		}
	}
	config, err := LoadConfig(system(prof.AgentConf))
	if err != nil || config.BoxID != point.BoxID || config.NodeID != point.NodeID || config.Generation != point.Generation {
		return nil, nil, errors.New("the backed-up agent identity does not match the selected run")
	}
	// A developer-hub backup never lands on the image, or the reverse: the
	// files would go to paths the other install does not read.
	if !prof.matches(config) {
		return nil, nil, fmt.Errorf("the backup comes from another kind of install; this box restores %s backups only", prof.Name)
	}
	config.Generation = generation
	conf, err := json.MarshalIndent(config, "", "  ")
	if err != nil {
		return nil, nil, err
	}
	if err := writeFileAtomic(system(prof.AgentConf), conf, 0o600); err != nil {
		return nil, nil, err
	}
	for _, name := range []string{"onemindd.env", "gateway.env"} {
		path := system(prof.Etc + "/" + name)
		old, err := os.ReadFile(path)
		if err != nil {
			return nil, nil, err
		}
		value := []byte(strings.TrimRight(string(old), "\n") + "\nONEMIND_NODE_ID=" + point.NodeID + "\n")
		if err := writeFileAtomic(path, value, 0o600); err != nil {
			return nil, nil, err
		}
	}
	swaps := []recoveryReplacement{{Source: system(prof.Etc), Dest: prof.live(prof.Etc)}}
	for _, dir := range prof.Custodians {
		swaps = append(swaps, recoveryReplacement{Source: system(dir), Dest: prof.live(dir)})
	}
	if !prof.agentConfInEtc() {
		swaps = append(swaps, recoveryReplacement{Source: system(prof.AgentConf), Dest: prof.live(prof.AgentConf)})
	}
	swaps = append(swaps,
		recoveryReplacement{Source: system(prof.AgentState + "/secrets"), Dest: prof.live(prof.AgentState + "/secrets")},
		recoveryReplacement{Source: gatewayDB, Dest: prof.live(prof.GatewayDB), KeepOwnership: true},
		recoveryReplacement{Source: filepath.Join(sysHooks, "audit.jsonl"), Dest: prof.live(prof.AuditLog), KeepOwnership: true},
		recoveryReplacement{Source: password, Dest: prof.live(restoreNodePassword)},
		recoveryReplacement{Source: k3s(prof.K3sData + "/server/token"), Dest: prof.live(prof.K3sData + "/server/token")},
		recoveryReplacement{Source: k3s(prof.K3sData + "/server/tls"), Dest: prof.live(prof.K3sData + "/server/tls")},
		recoveryReplacement{Source: k3s(prof.K3sData + "/server/cred"), Dest: prof.live(prof.K3sData + "/server/cred")},
		recoveryReplacement{Source: k3sDB, Dest: prof.live(prof.k3sDB()), KeepOwnership: true},
	)
	for _, db := range []string{prof.live(prof.GatewayDB), prof.live(prof.k3sDB())} {
		swaps = append(swaps, recoveryReplacement{Dest: db + "-wal"}, recoveryReplacement{Dest: db + "-shm"})
	}
	root := prof.live(prof.K3sData + "/storage")
	apps := make(map[string]AppSpec)
	dirs := make(map[string]bool)
	var databases []restoreDatabase
	for _, app := range index.Apps {
		unit := "app:" + app.ID
		if !recoveryAppUnit.MatchString(unit) || len(app.Paths) != 0 || len(app.SQLite) != 0 || len(app.VolumeSQLite) != 0 {
			return nil, nil, fmt.Errorf("app %q uses an unsupported exact-restore layout", app.ID)
		}
		apps[app.ID] = app
		appRoot := filepath.Join(stage, stagingName(unit))
		for _, v := range app.Volumes {
			if v.Namespace != "app-"+app.ID || !restoreVolumeName.MatchString(v.Volume) || !restoreVolumeName.MatchString(v.Claim) {
				return nil, nil, errors.New("the recovery index has a volume outside its app")
			}
			dest := filepath.Join(root, v.Volume+v.suffix())
			swaps = append(swaps, recoveryReplacement{Source: filepath.Join(appRoot, dest), Dest: dest})
		}
		for _, f := range app.Files {
			name := strings.TrimSuffix(filepath.Base(f.Path), ".pgdump")
			if f.Namespace != "onemind-db" || !restoreVolumeName.MatchString(f.Volume) || f.Claim != "data-postgres-0" ||
				!restoreRole.MatchString(name) || f.Path != "onemind-dumps/"+name+".pgdump" {
				return nil, nil, errors.New("the recovery index includes an unsupported database dump")
			}
			dest := filepath.Join(root, f.Volume+f.suffix())
			dump := filepath.Join(appRoot, dest, f.Path)
			if err := safeParent(dump); err != nil {
				return nil, nil, err
			}
			if st, err := os.Lstat(dump); err != nil || !st.Mode().IsRegular() {
				return nil, nil, fmt.Errorf("backup is missing the database dump for %s", app.ID)
			}
			databases = append(databases, restoreDatabase{app.ID, name, dump})
			if !dirs[dest] {
				empty, err := os.MkdirTemp(stage, "postgres-")
				if err != nil {
					return nil, nil, err
				}
				if err := os.Chown(empty, 999, 999); err != nil {
					return nil, nil, err
				}
				dirs[dest] = true
				swaps = append(swaps, recoveryReplacement{Source: empty, Dest: dest})
			}
		}
	}
	// If an installed app has no backup unit, the index cannot prove it
	// had no persistent data. Refuse rather than start it with empty data.
	for _, app := range strings.Fields(oldApps) {
		if _, ok := apps[app]; !ok || index.Snapshots["app:"+app] == "" {
			return nil, nil, fmt.Errorf("app %s is missing from the complete recovery point", app)
		}
	}
	for _, snap := range point.Snapshots {
		if name, ok := strings.CutPrefix(snap.Tag("unit"), "app:"); ok {
			if _, ok := apps[name]; !ok {
				return nil, nil, fmt.Errorf("app %s has a snapshot without a volume plan", name)
			}
		}
	}
	return swaps, databases, nil
}

func restoreDatabaseDumps(ctx context.Context, databases []restoreDatabase) error {
	if len(databases) != 0 {
		ready, cancel := context.WithTimeout(ctx, 5*time.Minute)
		err := waitForRecoveryPostgres(ready, 2*time.Second, recoveryPostgresQuery)
		cancel()
		if err != nil {
			return err
		}
	}
	for _, db := range databases {
		out, err := restoreKube(ctx, nil, "-n", "app-"+db.App, "get", "secret",
			"-l", "onemind.io/database=postgres", "-o", "json")
		var got struct {
			Items []struct{ Data map[string]string }
		}
		if err != nil || json.Unmarshal(out, &got) != nil || len(got.Items) != 1 {
			return fmt.Errorf("the database credentials for %s could not be uniquely found", db.App)
		}
		pw, err := base64.StdEncoding.DecodeString(got.Items[0].Data["PGPASSWORD"])
		user, userErr := base64.StdEncoding.DecodeString(got.Items[0].Data["PGUSER"])
		if err != nil || userErr != nil || string(user) != db.Name || !restorePassword.Match(pw) {
			return fmt.Errorf("the restored database credentials for %s are invalid", db.App)
		}
		sql := fmt.Appendf(nil,
			"CREATE ROLE %s LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '%s';\n"+
				"CREATE DATABASE %s OWNER %s;\nREVOKE ALL ON DATABASE %s FROM PUBLIC;\n"+
				"GRANT CONNECT, TEMPORARY ON DATABASE %s TO %s;\n"+
				"REVOKE CONNECT ON DATABASE postgres FROM PUBLIC;\nREVOKE CONNECT ON DATABASE template1 FROM PUBLIC;\n",
			db.Name, pw, db.Name, db.Name, db.Name, db.Name, db.Name)
		clear(pw)
		ddl, cancel := context.WithTimeout(ctx, 2*time.Minute)
		_, err = restorePostgres(ddl, bytes.NewReader(sql), "psql", "-X", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", "postgres", "-f", "-")
		cancel()
		clear(sql)
		if err != nil {
			return fmt.Errorf("could not create the restored database for %s", db.App)
		}
		f, err := os.Open(db.Dump)
		if err != nil {
			return err
		}
		_, err = restorePostgres(ctx, f, "pg_restore", "-U", "postgres", "--no-owner", "--role="+db.Name,
			"--exit-on-error", "--single-transaction", "-d", db.Name)
		f.Close()
		if err != nil {
			return fmt.Errorf("could not load the archived database for %s", db.App)
		}
	}
	return nil
}

// activationProfile is the profile of a box that may activate a restore now.
// Every refusal here happens before any file or service changes.
func activationProfile(cfg Config) (recoveryProfile, error) {
	prof, err := recoveryProfileFor(cfg)
	if err != nil {
		return prof, err
	}
	if prof.NotYet != "" {
		return prof, errors.New(prof.NotYet)
	}
	if !prof.matches(cfg) || len(cfg.Targets) != 0 {
		return prof, fmt.Errorf("exact activation supports a clean %s install with no backup destinations configured", prof.Name)
	}
	return prof, nil
}

func applyExactInstall(ctx context.Context, cfg Config, repo *Restic, point BoxRecoveryPoint, index RecoveryIndex, stage string) (applyErr error) {
	prof, err := activationProfile(cfg)
	if err != nil {
		return err
	}
	if _, err := os.Stat(prof.live(prof.Guard)); err != nil {
		return errors.New("this installation is missing the restore boot guard")
	}
	unlock, err := recoveryLock(prof)
	if err != nil {
		return err
	}
	defer unlock()
	restoreMarker := prof.marker()
	if _, err := os.Lstat(restoreMarker); !errors.Is(err, os.ErrNotExist) {
		return errors.New("an unfinished exact restore exists; roll it back before starting again")
	}
	agent := &Agent{Cfg: Config{BoxID: point.BoxID, NodeID: point.NodeID}}
	newest, err := agent.newestFence(ctx, repo)
	if err != nil {
		return err
	}
	generation := max(newest, point.Generation) + 1
	swaps, databases, err := prepareExactInstall(ctx, prof, stage, point, index, generation)
	if err != nil {
		return err
	}
	// Tombstone the clean box's WAL files only while its services are stopped.
	if err := stopRecoveryServices(ctx, prof); err != nil {
		return err
	}
	tx, err := prepareRecoveryTransaction(ctx, restoreMarker, swaps)
	if err != nil {
		_ = startRecoveryServices(ctx, prof)
		return err
	}
	// On failure the marker and old files survive. Stop any units started
	// for health checks before allowing the owner to roll back.
	defer func() {
		if applyErr != nil {
			stop, cancel := context.WithTimeout(context.Background(), time.Minute)
			defer cancel()
			_ = stopRecoveryServices(stop, prof)
		}
		_ = os.Remove(restoreChecking)
	}()
	if err := tx.apply(ctx); err != nil {
		return err
	}
	if err := os.WriteFile(restoreChecking, nil, 0o600); err != nil {
		return err
	}
	if err := applyRecoveryName(ctx, prof); err != nil {
		return err
	}
	if err := restoreSystemctl(ctx, "start", "k3s.service"); err != nil {
		return err
	}
	if err := restoreDatabaseDumps(ctx, databases); err != nil {
		return err
	}
	for _, app := range index.Apps {
		namespace := "app-" + app.ID
		workloads, err := restoreKube(ctx, nil, "-n", namespace, "get", "deployments,statefulsets", "-o", "name")
		if err != nil || len(strings.Fields(string(workloads))) == 0 {
			return fmt.Errorf("no supported serving workloads were restored for %s", app.ID)
		}
		for _, name := range strings.Fields(string(workloads)) {
			if _, err := restoreKube(ctx, nil, "-n", namespace, "rollout", "restart", name); err != nil {
				return fmt.Errorf("could not create fresh pods for restored app %s", app.ID)
			}
			if _, err := restoreKube(ctx, nil, "-n", namespace, "rollout", "status", name, "--timeout=5m"); err != nil {
				return fmt.Errorf("restored app %s never became ready", app.ID)
			}
		}
	}
	// Keep the backup agent off until the fence is durable.
	if err := restoreSystemctl(ctx, "start", "onemind-gateway.service"); err != nil {
		return err
	}
	ready, cancel := context.WithTimeout(ctx, 3*time.Minute)
	defer cancel()
	if _, err := restoreCommand(ready, nil, "/usr/bin/curl", "--retry", "60", "--retry-delay", "2", "--retry-connrefused",
		"--max-time", "3", "--fail", "--silent", "http://127.0.0.1:8080/healthz"); err != nil {
		return errors.New("the restored gateway did not become healthy")
	}
	agent.Cfg.Generation = generation
	tx.FenceStarted = true
	if err := tx.persist(ctx, restoreMarker); err != nil {
		return err
	}
	result, err := repo.BackupStdin(ctx, "fence", strings.NewReader(fmt.Sprintf("generation=%d\n", generation)), agent.baseTags("fence"), point.NodeID)
	if err != nil || result.Incomplete {
		return errors.New("could not fence the previous box on its USB target")
	}
	if err := os.Remove(restoreMarker); err != nil {
		return err
	}
	if err := syncRecoveryFS(ctx, prof.live(prof.AgentState)); err != nil {
		return err
	}
	tx.cleanup()
	// Everything in the start list that the health checks above did not start.
	var rest []string
	for _, unit := range prof.Start {
		if unit != "k3s.service" && unit != "onemind-gateway.service" {
			rest = append(rest, unit)
		}
	}
	return restoreSystemctl(ctx, append([]string{"start"}, rest...)...)
}

// applyRecoveryName gives the running system the name now saved in the settings folder (the adopted one after a
// swap, the clean box's own after a rollback), so avahi answers to it before k3s and the gateway start. Every
// later boot applies the same file before avahi. Nothing to do on an install without a saved name.
func applyRecoveryName(ctx context.Context, prof recoveryProfile) error {
	if prof.HostnameUnit == "" {
		return nil
	}
	if err := restoreSystemctl(ctx, "start", prof.HostnameUnit); err != nil {
		return fmt.Errorf("could not give this box the backed-up box's name: %w", err)
	}
	// avahi reads the name when it starts; the alias list (old names that keep answering) came with the settings.
	for _, unit := range []string{"avahi-daemon.service", "onemind-mdns-aliases.service"} {
		if err := restoreSystemctl(ctx, "try-restart", unit); err != nil {
			log.Printf("box recovery: %v; other devices see the box's name after the next boot", err)
		}
	}
	return nil
}

func recoveryLock(prof recoveryProfile) (func(), error) {
	path := prof.lockFile()
	if err := safeParent(path); err != nil {
		return nil, err
	}
	f, err := os.OpenFile(path, os.O_CREATE|os.O_RDWR|unix.O_NOFOLLOW, 0o600)
	if err != nil {
		return nil, err
	}
	if err := unix.Flock(int(f.Fd()), unix.LOCK_EX|unix.LOCK_NB); err != nil {
		f.Close()
		return nil, errors.New("another exact restore operation is running")
	}
	return func() { f.Close() }, nil
}

// unfinishedRestore finds the one profile with a restore marker. It needs no
// settings file: a failed activation may already have replaced it.
func unfinishedRestore(profiles []recoveryProfile) (recoveryProfile, error) {
	var found []recoveryProfile
	for _, prof := range profiles {
		if _, err := os.Lstat(prof.marker()); err == nil {
			found = append(found, prof)
		}
	}
	switch len(found) {
	case 0:
		return recoveryProfile{}, errors.New("there is no unfinished whole-box restore to roll back")
	case 1:
		return found[0], nil
	default:
		return recoveryProfile{}, errors.New("restore markers exist for more than one install layout; roll back by hand")
	}
}

// RollbackExactInstall restores the clean installation's original paths after
// an activation stopped before it tried to fence the source.
func RollbackExactInstall(ctx context.Context) error {
	prof, err := unfinishedRestore([]recoveryProfile{recoveryProfiles[RecoveryDeveloper], recoveryProfiles[RecoveryImage]})
	if err != nil {
		return err
	}
	unlock, err := recoveryLock(prof)
	if err != nil {
		return err
	}
	defer unlock()
	restoreMarker := prof.marker()
	if err := safeParent(restoreMarker); err != nil {
		return err
	}
	body, err := os.ReadFile(restoreMarker)
	if err != nil {
		return err
	}
	var tx recoveryTransaction
	if err := json.Unmarshal(body, &tx); err != nil {
		return err
	}
	if tx.FenceStarted {
		return errors.New("fencing may already have committed; keep both boxes separate and recover from the journal before restarting either")
	}
	if err := stopRecoveryServices(ctx, prof); err != nil {
		return err
	}
	for _, swap := range tx.Swaps {
		if filepath.Dir(swap.Work) != filepath.Dir(swap.Dest) || !strings.HasPrefix(filepath.Base(swap.Work), ".onemind-recovery-") {
			return errors.New("recovery journal contains an invalid work path")
		}
		for _, path := range []string{swap.Work, swap.Dest} {
			if err := safeParent(path); err != nil {
				return err
			}
		}
	}
	if err := tx.rollback(ctx); err != nil {
		return err
	}
	// The clean box's own saved name is back in place: give the running system that name again.
	if err := applyRecoveryName(ctx, prof); err != nil {
		log.Printf("box recovery: rolled back, but the box's name was not re-applied (%v); the next boot applies it", err)
	}
	if err := os.Remove(restoreChecking); err != nil && !errors.Is(err, os.ErrNotExist) {
		return err
	}
	if err := os.Remove(restoreMarker); err != nil {
		return err
	}
	if err := syncRecoveryFS(ctx, prof.live(prof.AgentState)); err != nil {
		return err
	}
	tx.cleanup()
	return startRecoveryServices(ctx, prof)
}
