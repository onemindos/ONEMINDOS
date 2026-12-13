#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
umask 077
unit=onemind-labgrid-latitude-pxe
root=/var/lib/onemind-latitude-pxe
directory=/run/$unit
script=/opt/onemind-latitude/pxe.sh

case "${1:-}" in
  start)
    systemctl is-active --quiet "$unit" && exit 0
    systemd-run --quiet --collect --unit="$unit" --property=Type=notify --property=NotifyAccess=all \
      --property=RuntimeDirectory="$unit" --property=RuntimeMaxSec=50m \
      --property="ExecStopPost=$script cleanup" "$script" serve
    exit
    ;;
  stop)
    if [[ $(systemctl show "$unit" --property=LoadState --value) != not-found ]]; then
      systemctl stop "$unit"
    fi
    exec "$script" cleanup
    ;;
  cleanup)
    handles=$(nft -a list chain inet meshcentral input | awk -v tag="$unit" '$0 ~ "comment \"" tag "\"" {print $NF}')
    for handle in $handles; do nft delete rule inet meshcentral input handle "$handle"; done
    exit
    ;;
  serve) ;;
  *) exit 64 ;;
esac

mac=$(cat /etc/onemind-latitude/mac)
[[ $mac =~ ^([[:xdigit:]]{2}:){5}[[:xdigit:]]{2}$ ]]
ip=$(ip -4 -o addr show dev eth0 scope global | awk 'NR == 1 {split($4,a,"/"); print a[1]}')
net=$(ip -4 route show dev eth0 proto kernel scope link | awk 'NR == 1 {split($1,a,"/"); print a[1]}')
[[ -n $ip && -n $net ]]
test -s "$root/tftp/onemind-lab-pxe.efi"
test -s "$root/http/installer.iso"
if [[ -r $root/manifest.json ]]; then
    python3 -c 'import hashlib,json,sys
from pathlib import Path
path = Path(sys.argv[1])
manifest = json.loads((path / "manifest.json").read_text())
for artifact, key in (("tftp/onemind-lab-pxe.efi","efi_sha256"), ("http/installer.iso","iso_sha256")):
    with (path / artifact).open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != manifest[key]:
            raise SystemExit("Staged Latitude artifact checksum mismatch: " + artifact)' "$root"
fi

cat > "$directory/dnsmasq.conf" <<CONFIG
port=0
interface=eth0
bind-interfaces
dhcp-range=$net,proxy,255.255.255.0
dhcp-mac=set:latitude,$mac
dhcp-ignore=tag:!latitude
dhcp-boot=tag:latitude,onemind-lab-pxe.efi,,$ip
enable-tftp=eth0
tftp-root=$root/tftp
pxe-service=tag:latitude,BC_EFI,"OneMind Latitude lab",onemind-lab-pxe.efi,$ip
pxe-service=tag:latitude,X86-64_EFI,"OneMind Latitude lab",onemind-lab-pxe.efi,$ip
CONFIG

dnsmasq --test --conf-file="$directory/dnsmasq.conf"
if [[ -n $(ss -H -lnu '( sport = :67 or sport = :69 or sport = :4011 )') ||
      -n $(ss -H -lnt 'sport = :18080') ]]; then
    echo 'CT 100 PXE ports are in use. The Latitude offer was not started.' >&2
    exit 1
fi

python3 -m http.server 18080 --bind "$ip" --directory "$root/http" &
http_pid=$!
dnsmasq --no-daemon --conf-file="$directory/dnsmasq.conf" &
pxe_pid=$!
for _ in {1..20}; do
    kill -0 "$http_pid" "$pxe_pid" || exit 1
    if ss -H -lntp 'sport = :18080' | grep -Fq "pid=$http_pid," &&
       ss -H -lnup 'sport = :67' | grep -Fq "pid=$pxe_pid,"; then
        nft -f - <<RULES
insert rule inet meshcentral input iifname eth0 ether saddr $mac udp dport { 67, 69, 4011 } accept comment "$unit"
insert rule inet meshcentral input iifname eth0 ether saddr $mac tcp dport 18080 accept comment "$unit"
insert rule inet meshcentral input iifname eth0 ether saddr != $mac tcp dport 18080 drop comment "$unit"
insert rule inet meshcentral input iifname eth0 ether saddr != $mac udp dport { 69, 4011 } drop comment "$unit"
RULES
        systemd-notify --ready
        wait -n
        exit 1
    fi
    sleep 0.25
done
exit 1
