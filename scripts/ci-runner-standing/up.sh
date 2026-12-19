#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# up.sh [N]: create (or complete) a pool of N standing runner VMs on a Proxmox host and register them.
# Idempotent: an existing pool, template or VM is kept; only missing pieces are made. Runs on the operator's
# machine. Needs: runner.env (copy runner.env.example), ssh root access to PVE_SSH, SSH_KEY and its .pub,
# `gh` logged in as an org admin, jq. Check the host's free memory first: each runner takes MEMORY_MB.
set -euo pipefail
N=${1:-2}; D=$(cd "$(dirname "$0")" && pwd)
. "$D/runner.env"
key=${SSH_KEY/#\~/$HOME}
H(){ ssh -o BatchMode=yes "$PVE_SSH" "$@"; }
G(){ ssh -n -i "$key" -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$D/known_hosts" \
  -o ConnectTimeout=15 "root@$1" "${@:2}"; }
T=$TEMPLATE_ID; U=onemind-ci-runner-user.yaml; K=onemind-ci-runner-hook.sh

# 1. pool, snippets, template
H "pvesh get /pools/$POOL >/dev/null 2>&1 || pvesh create /pools --poolid $POOL --comment 'OneMind standing CI runners'"
sed "s|@SSH_PUBKEY@|$(cat "$key.pub")|" "$D/user-data.yaml.in" | H "cat > $SNIPPETS_DIR/$U"
H "cat > $SNIPPETS_DIR/$K && chmod 755 $SNIPPETS_DIR/$K" < "$D/hook.sh"
if ! H "qm status $T" >/dev/null 2>&1; then
  H "cd $(dirname "$IMG") && grep -E ' \\*?$(basename "$IMG")\$' SHA256SUMS | sed 's/ \\*/  /' | sha256sum -c -" \
    || { echo "image checksum FAILED"; exit 1; }
  H "qm create $T --name $NAME_PREFIX-template --pool $POOL --cores $CORES --cpu host --memory $MEMORY_MB --balloon 0 \
    --machine q35 --ostype l26 --scsihw virtio-scsi-single --scsi0 $STORAGE:0,import-from=$IMG,discard=on,iothread=1,ssd=1 \
    --ide2 $STORAGE:cloudinit --boot order=scsi0 --serial0 socket --vga serial0 --net0 virtio,bridge=$BRIDGE \
    --ipconfig0 ip=dhcp --agent enabled=1 --onboot 1 --cicustom user=$SNIPPETS:snippets/$U \
    --hookscript $SNIPPETS:snippets/$K && qm resize $T scsi0 ${DISK_GB}G && qm template $T"
fi
# 2. full clones, started
for i in $(seq 1 "$N"); do
  id=$((T + i)); nm=$(printf '%s-%02d' "$NAME_PREFIX" "$i")
  H "qm status $id" >/dev/null 2>&1 || H "qm clone $T $id --name $nm --full 1 --pool $POOL --storage $STORAGE"
  [ "$(H "qm status $id" | awk '{print $2}')" = running ] || H "qm start $id"
done
# 3. IPv4 addresses from the guest agent (up to ~5 min each), kept in vms.txt (machine-specific, not committed)
for i in $(seq 1 "$N"); do
  id=$((T + i)); nm=$(printf '%s-%02d' "$NAME_PREFIX" "$i"); ip=
  for _ in $(seq 1 60); do
    ip=$(H "qm guest cmd $id network-get-interfaces 2>/dev/null" | jq -r '.[]|select(.name!="lo" and (.name|startswith("docker")|not))
      |."ip-addresses"[]?|select(."ip-address-type"=="ipv4")|."ip-address"' 2>/dev/null | head -1 || true)
    [ -n "$ip" ] && break; sleep 5
  done
  [ -n "$ip" ] || { echo "$nm: no IP from the guest agent"; exit 1; }
  echo "$nm $id $ip"
done > "$D/vms.txt"
cat "$D/vms.txt"
# 4. provision and register, in parallel; logs in logs/
mkdir -p "$D/logs"
while read -r nm _ ip; do
  ( ssh-keygen -R "$ip" -f "$D/known_hosts" >/dev/null 2>&1 || true
    G "$ip" 'cloud-init status --wait >/dev/null 2>&1; rm -rf /root/onemind-ci; mkdir -p /root/onemind-ci'
    tar -C "$D" -cf - job-started.sh job-clean.sh job-done.sh provision.sh runner.env -C "$D/../ci-runner-kvm" runner.pin \
      | G "$ip" 'tar -C /root/onemind-ci -xf - && sh /root/onemind-ci/provision.sh'
    "$D/register.sh" "$nm" "$ip" ) > "$D/logs/$nm.log" 2>&1 &
done < "$D/vms.txt"
wait
tail -n 2 "$D"/logs/*.log
gh api "orgs/$GH_ORG/actions/runners?per_page=100" --paginate \
  --jq ".runners[]|select(.name|startswith(\"onemind-$NAME_PREFIX-\"))|\"\(.name) \(.status) busy=\(.busy)\""
