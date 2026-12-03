// SPDX-License-Identifier: Apache-2.0

package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"regexp"
	"strings"
	"syscall"

	"github.com/onemindos/onemindos/internal/backup"
)

// On the OneMind image the read-and-verify run happens inside the sandboxed
// onemind-box-recovery.service (os/rootfs/layers/onemind/usr/lib/systemd/system).
// The owner's command writes the request and the kit key into this root-only
// tmpfs folder, starts the unit, waits and prints what the unit wrote.
const (
	requestDir   = "/run/onemind/box-recovery"
	recoveryUnit = "onemind-box-recovery.service"
	inUnitEnv    = "ONEMIND_BOX_RECOVERY_UNIT"
	// The unit may write only here and in requestDir (its ReadWritePaths); the
	// staged tree goes under it. test/unit/test_image_backups.py keeps the two equal.
	imageStagingRoot = "/data/onemind/backup"
)

// Settings files of the two installs, in the order they are tried.
var defaultConfs = []string{"/etc/onemind/backup-agent.json", "/data/onemind/backup/agent.json"}

var (
	requestPath = regexp.MustCompile(`^/[A-Za-z0-9._/-]{1,254}$`)
	requestID   = regexp.MustCompile(`^[A-Za-z0-9._:-]{1,128}$`)
)

func main() { os.Exit(run(os.Args[1:])) }

func defaultConf() string {
	if c := os.Getenv("ONEMIND_BACKUP_CONF"); c != "" {
		return c
	}
	for _, c := range defaultConfs {
		if _, err := os.Stat(c); err == nil {
			return c
		}
	}
	return defaultConfs[0]
}

func run(args []string) int {
	fs := flag.NewFlagSet("onemind-box-recovery", flag.ContinueOnError)
	conf := fs.String("config", defaultConf(), "backup agent config")
	mount := fs.String("usb-mount", "", "absolute mount point of the backup USB disk")
	box := fs.String("box", "", "old box ID from the recovery kit")
	run := fs.String("run", "", "complete backup run ID")
	staging := fs.String("staging", "", "existing directory for a private recovery staging tree")
	confirm := fs.String("confirm", "", "repeat the source box ID to apply an exact restore (Debian developer hub only for now)")
	rollback := fs.Bool("rollback", false, "return to the clean installation after an interrupted restore")
	if err := fs.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			return 0
		}
		return 2
	}
	if fs.NArg() != 0 || (!*rollback && (*mount == "" || *box == "" || *run == "" || *staging == "")) ||
		(*confirm != "" && *confirm != *box) {
		fmt.Fprintln(os.Stderr, "provide --usb-mount, --box, --run and --staging; read the recovery key from standard input")
		return 2
	}
	if os.Geteuid() != 0 {
		fmt.Fprintln(os.Stderr, "backup recovery must be started by the owner from the root console")
		return 2
	}
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancel()
	if *rollback {
		if err := backup.RollbackExactInstall(ctx); err != nil {
			fmt.Fprintln(os.Stderr, err)
			return 1
		}
		return 0
	}
	cfg, err := backup.LoadConfig(*conf)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	// An activation on the image is refused inside RecoverExactUSB before the key is read.
	if cfg.RecoveryProfile == backup.RecoveryImage && *confirm == "" && os.Getenv(inUnitEnv) != "1" {
		return viaUnit(ctx, requestDir, recoveryRequest{Mount: *mount, Box: *box, Run: *run, Staging: *staging}, os.Stdin)
	}
	dir, err := backup.RecoverExactUSB(ctx, cfg, *mount, *box, *run, os.Stdin, *staging, *confirm != "")
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	fmt.Println(dir)
	return 0
}

type recoveryRequest struct{ Mount, Box, Run, Staging string }

// env is the unit's EnvironmentFile. Every value is checked first, so no
// value can add a line, a second argument or a shell word.
func (r recoveryRequest) env() (string, error) {
	for _, p := range []string{r.Mount, r.Staging} {
		if !requestPath.MatchString(p) || filepath.Clean(p) != p || strings.Contains(p, "/../") {
			return "", fmt.Errorf("%q: use a plain absolute path (letters, digits, '.', '_', '-', '/')", p)
		}
	}
	if r.Staging != imageStagingRoot && !strings.HasPrefix(r.Staging, imageStagingRoot+"/") {
		return "", fmt.Errorf("on the OneMind image the staging folder must be %s or a folder inside it", imageStagingRoot)
	}
	for _, id := range []string{r.Box, r.Run} {
		if !requestID.MatchString(id) {
			return "", fmt.Errorf("%q is not a box or run ID", id)
		}
	}
	return fmt.Sprintf("ONEMIND_RECOVERY_USB=%s\nONEMIND_RECOVERY_BOX=%s\nONEMIND_RECOVERY_RUN=%s\nONEMIND_RECOVERY_STAGING=%s\n",
		r.Mount, r.Box, r.Run, r.Staging), nil
}

// writeRequest puts the request and the key where the unit reads them. The
// folder is root's own (0700, never a link); a stale request is replaced.
func writeRequest(dir string, r recoveryRequest, key io.Reader) error {
	env, err := r.env()
	if err != nil {
		return err
	}
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return err
	}
	st, err := os.Lstat(dir)
	if err != nil || !st.IsDir() || int(st.Sys().(*syscall.Stat_t).Uid) != os.Geteuid() {
		return fmt.Errorf("%s must be a folder owned by root", dir)
	}
	if err := os.Chmod(dir, 0o700); err != nil {
		return err
	}
	pw, err := io.ReadAll(io.LimitReader(key, 259))
	defer clear(pw)
	if err != nil || len(pw) == 0 {
		return errors.New("enter one recovery key from the kit on standard input")
	}
	for name, body := range map[string][]byte{"key": pw, "request.env": []byte(env)} {
		path := filepath.Join(dir, name)
		if err := os.Remove(path); err != nil && !errors.Is(err, os.ErrNotExist) {
			return err
		}
		f, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL|syscall.O_NOFOLLOW, 0o600)
		if err != nil {
			return err
		}
		_, err = f.Write(body)
		if cerr := f.Close(); err == nil {
			err = cerr
		}
		if err != nil {
			return err
		}
	}
	for _, name := range []string{"result", "error"} {
		_ = os.Remove(filepath.Join(dir, name))
	}
	return nil
}

func viaUnit(ctx context.Context, dir string, r recoveryRequest, key io.Reader) int {
	if err := writeRequest(dir, r, key); err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 2
	}
	defer func() {
		_ = os.Remove(filepath.Join(dir, "key"))
		_ = os.Remove(filepath.Join(dir, "request.env"))
	}()
	// A oneshot: systemctl start returns when the run has finished.
	runErr := exec.CommandContext(ctx, "/usr/bin/systemctl", "start", recoveryUnit).Run()
	out, resErr := os.ReadFile(filepath.Join(dir, "result"))
	if resErr == nil {
		os.Stdout.Write(out)
	}
	if out, err := os.ReadFile(filepath.Join(dir, "error")); err == nil {
		os.Stderr.Write(out)
	}
	// A unit whose conditions failed "starts" without running: no path printed is no success.
	if runErr != nil || resErr != nil || len(out) == 0 {
		fmt.Fprintf(os.Stderr, "the check did not pass (journalctl -u %s)\n", recoveryUnit)
		return 1
	}
	return 0
}
