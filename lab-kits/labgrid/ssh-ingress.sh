#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
tag=onemind-latitude-ssh
case "${1:-}" in
    start)
        read -r ip mac < /etc/onemind-latitude/ssh-source
        [[ $ip =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ && $mac =~ ^([[:xdigit:]]{2}:){5}[[:xdigit:]]{2}$ ]]
        nft insert rule inet meshcentral input iifname eth0 ip saddr "$ip" ether saddr "$mac" tcp dport 2222 accept comment "$tag"
        ;;
    stop)
        handles=$(nft -a list chain inet meshcentral input | awk -v tag="$tag" '$0 ~ "comment \"" tag "\"" {print $NF}')
        for handle in $handles; do nft delete rule inet meshcentral input handle "$handle"; done
        ;;
    *) exit 64 ;;
esac
