# SPDX-License-Identifier: Apache-2.0
"""GET /v1/instance/address (WO-115): the name a dashboard opened by IP address sends people to, so their apps open."""

from dataclasses import replace

import pytest
from conftest import ADULT, AGENT, GUEST, OWNER, make_client

from onemind_core.netconf import NetSettings

PATH = "/v1/instance/address"


def ask(settings, clock, tmp_path, headers=OWNER, **net):
    section = NetSettings(**{"box_name": "box1", "hostname_file": tmp_path / "hostname", "tls_dir": tmp_path / "tls", **net})
    with make_client(replace(settings, sections={"net": section}), clock) as c:
        return section, c.get(PATH, headers=headers)


@pytest.mark.parametrize("headers", [OWNER, ADULT, GUEST, AGENT])
def test_everyone_signed_in_reads_the_name_the_app_proxy_answers_to(settings, clock, tmp_path, headers):
    net, r = ask(settings, clock, tmp_path, headers, tls=True)
    assert r.status_code == 200
    assert r.json() == {"name": "box1.local", "url": "https://box1.local"}
    assert r.json()["name"] in net.box_domains()


def test_nobody_reads_it_before_signing_in(settings, clock, tmp_path):
    assert ask(settings, clock, tmp_path, headers={})[1].status_code == 401


def test_it_is_the_boxs_own_name_never_the_shared_one(settings, clock, tmp_path):
    # #1719: onemind.local may be another box on the same network.
    assert ask(settings, clock, tmp_path, tls=True)[1].json()["name"] != "onemind.local"


def test_it_follows_a_rename(settings, clock, tmp_path):
    (tmp_path / "hostname").write_text("kitchen\n")
    assert ask(settings, clock, tmp_path, tls=True)[1].json() == {"name": "kitchen.local", "url": "https://kitchen.local"}


@pytest.mark.parametrize("net, url", [
    ({"tls": True, "https_ports": ("8443", "443")}, "https://box1.local"),
    ({"tls": True, "https_ports": ("8443",)}, "https://box1.local:8443"),
    ({}, "http://box1.local:8080"),
])
def test_the_address_names_the_port_only_when_a_browser_needs_it(settings, clock, tmp_path, net, url):
    assert ask(replace(settings, port=8080), clock, tmp_path, **net)[1].json()["url"] == url
