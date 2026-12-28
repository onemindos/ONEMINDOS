# SPDX-License-Identifier: Apache-2.0
"""What comes through the owner's relay is the internet, never home (NETWORKING.md §4.4).

The relay passes internet connections on over its WireGuard link (om-relay) from its own link address. The gateway
must read that peer as public: a home ("lan") reading would let anyone on the internet sign in with a password
alone, accept an invitation or use the box's code (identity/service.py is_home). The host firewall fences the link
too (host.nft chain relay); this is the gateway's own half, so neither depends on the other."""

import ipaddress

import pytest

from onemind_core.netconf import NetSettings
from onemind_core.netpath import LAN_NETS, POD_NETS, RELAY_LINK_NETS, PathClassifier, path_of_peer, tier_admits
from onemind_core.ca import MESH_NETS

RELAY_PEER = "198.18.255.253"  # the relay's end of the link (internal/relay RelayLinkNet)


@pytest.mark.parametrize("peer", [RELAY_PEER, "198.18.255.254", "::ffff:198.18.255.253"])
def test_relay_link_peer_is_public_never_home(peer):
    assert path_of_peer(peer) == "public"
    assert not tier_admits("private", path_of_peer(peer))
    assert not tier_admits("mesh", path_of_peer(peer))


def test_relay_link_is_outside_every_home_pod_and_mesh_range():
    for r in RELAY_LINK_NETS:
        for n in LAN_NETS + POD_NETS + MESH_NETS:
            assert not (r.version == n.version and r.overlaps(n)), f"{r} overlaps {n}"
        assert not r.is_global  # never routed on the internet (RFC 2544), so it cannot be someone else's address


def test_neighbours_of_the_link_keep_their_old_reading():
    assert path_of_peer("198.18.255.251") == "unknown"   # the rest of 198.18/15 is not the link: fails closed
    assert path_of_peer("192.168.1.236") == "lan"
    assert path_of_peer("100.64.0.1") == "mesh"


def test_a_header_from_the_relay_cannot_claim_home():
    classify = PathClassifier(())
    assert classify(RELAY_PEER, {"x-onemind-path": "lan"}) == "public"


def test_the_relay_link_can_never_be_a_trusted_edge():
    for spec in ("198.18.255.252/30", "198.18.0.0/15", "198.18.255.253/32", "10.0.0.0/8,198.18.255.254"):
        with pytest.raises(ValueError, match="relay link"):
            NetSettings(trusted_proxies=spec).validate()
    NetSettings(trusted_proxies="127.0.0.0/8,::1").validate()


def test_go_and_python_name_the_same_link_network():
    import pathlib
    go = (pathlib.Path(__file__).resolve().parents[2] / "internal" / "relay" / "link.go").read_text(encoding="utf-8")
    assert f'RelayLinkNet  = "{RELAY_LINK_NETS[0]}"' in go
    assert ipaddress.ip_address(RELAY_PEER) in RELAY_LINK_NETS[0]
