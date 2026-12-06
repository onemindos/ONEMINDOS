// SPDX-License-Identifier: Apache-2.0

package backup

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"
)

// A whole-box restore makes the new machine the old box: same name, same k3s node (#1719 follow-up).
//
// Since #1720 every image box names itself onemind-<6 characters> from its machine id on its first boot. A
// factory reset wipes /data (the saved name and the kept machine id) and a replacement machine has its own id, so
// the box a restore runs on never has the backed-up box's name. Requiring the two to match refused every restore.
//
// The restore replaces the settings folder (Etc) whole, and on the image the box's saved name and the k3s
// node-name pin live there. So before the swap the staged settings get:
//   - a K3S_NODE_NAME pin for the backed-up node, so k3s starts as the old node whatever the kernel's name
//     (the same pin internal/host/rename.go writes on the first rename);
//   - the saved name: the backup's own when it has one (a seeded or owner-chosen name), otherwise the node's
//     name, which is the name a box that never had a saved name ran under (every box before #1720: onemind).
//
// After the swap the HostnameUnit applies the name at once, and every later boot applies it before avahi
// (SeedHostname leaves a saved name alone). gateway.env comes from the backup, so the gateway's box name, its
// certificate names and the join QR are the old box's too; the box CA itself is restored by the identity step.
// Only a backup whose name cannot be adopted is refused.

var (
	recoveryNodeName = regexp.MustCompile(`^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?$`)
	recoveryHostName = regexp.MustCompile(`^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$`)
)

// adoptRecoveryName returns the name the restored box will have. system is the staged system folder (staged paths
// keep their live paths below it), nodes the backed-up k3s node list (one per line) and hostname this machine's
// name now. On the image it writes the name and the node pin into the staged settings folder; on the developer hub
// it writes nothing and needs hostname to be the node's name.
func adoptRecoveryName(prof recoveryProfile, system, nodes, hostname string) (string, error) {
	found := strings.Fields(nodes)
	if len(found) != 1 {
		return "", fmt.Errorf("the backup's Kubernetes datastore must hold exactly one Kubernetes node (it holds %d); this backup cannot be restored whole", len(found))
	}
	node := found[0]
	if prof.HostnameFile == "" {
		if node != hostname {
			return "", fmt.Errorf("this machine is named %q but the backed-up box was %q; set the same name "+
				"(hostnamectl set-hostname %s), reboot and run the restore again", hostname, node, node)
		}
		return node, nil
	}
	if !recoveryNodeName.MatchString(node) {
		return "", fmt.Errorf("the backed-up Kubernetes node name %q is not valid; this backup cannot be restored whole", node)
	}
	pinFile := filepath.Join(system, prof.K3sEnv)
	pin, err := readRecoveryNameFile(pinFile)
	if err != nil {
		return "", err
	}
	pinned := ""
	for _, line := range strings.Split(pin, "\n") {
		if v, ok := strings.CutPrefix(strings.TrimSpace(line), "K3S_NODE_NAME="); ok {
			pinned = strings.TrimSpace(v)
		}
	}
	switch {
	case pinned == "":
		if pin != "" && !strings.HasSuffix(pin, "\n") {
			pin += "\n"
		}
		if err := writeRecoveryNameFile(pinFile, pin+"K3S_NODE_NAME="+node+"\n"); err != nil {
			return "", err
		}
	case pinned != node:
		return "", fmt.Errorf("the backup's settings pin the Kubernetes node %q, which does not match the backed-up node %q; this backup is inconsistent", pinned, node)
	}
	nameFile := filepath.Join(system, prof.HostnameFile)
	saved, err := readRecoveryNameFile(nameFile)
	if err != nil {
		return "", err
	}
	if name := strings.TrimSpace(saved); saved != "" {
		if !recoveryHostName.MatchString(name) {
			return "", fmt.Errorf("the backup's saved box name %q is not a host name; this backup cannot be restored whole", name)
		}
		return name, nil
	}
	if !recoveryHostName.MatchString(node) {
		return "", fmt.Errorf("the backed-up box has no saved name and its node name %q is not a host name; this backup cannot be restored whole", node)
	}
	if err := writeRecoveryNameFile(nameFile, node+"\n"); err != nil {
		return "", err
	}
	return node, nil
}

// readRecoveryNameFile reads a small staged settings file, "" when it is missing. A link or a non-file is refused.
func readRecoveryNameFile(path string) (string, error) {
	if err := safeParent(path); err != nil {
		return "", err
	}
	st, err := os.Lstat(path)
	if errors.Is(err, os.ErrNotExist) {
		return "", nil
	}
	if err != nil {
		return "", err
	}
	if !st.Mode().IsRegular() || st.Size() > 4096 {
		return "", fmt.Errorf("the backup's %s is not a small regular file", filepath.Base(path))
	}
	b, err := os.ReadFile(path)
	return string(b), err
}

func writeRecoveryNameFile(path, body string) error {
	if err := safeParent(path); err != nil {
		return err
	}
	return writeFileAtomic(path, []byte(body), 0o644)
}
