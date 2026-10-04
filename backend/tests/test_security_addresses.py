"""What counts as an address the engine may talk to.

`is_public_address` is the ONE definition shared by the gateway (every resolved answer, every redirect hop)
and the browser route guard, so a gap in it is a gap in both. The standard library's `is_global` is a list of
ranges somebody chose to mark private; anything it leaves out reads as public. The IPv6 forms below are the
ones it leaves out — each embeds or aliases an address the guard exists to keep the engine away from.
"""

import pytest

from phiuto.scraping import is_public_address

NOT_PUBLIC = [
    # IPv4
    "127.0.0.1", "10.0.0.1", "172.16.5.4", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0",
    "224.0.0.1", "255.255.255.255", "198.18.0.1", "192.0.2.1", "240.0.0.1",
    # IPv6 the standard library already knows
    "::1", "::", "fe80::1", "fc00::1", "fd00::1", "ff02::1", "2001:db8::1", "2001::1", "100::1", "fe80::1%eth0",
    # embedded IPv4, unwrapped: judged by the address inside (v4-mapped and the NAT64 /96 only)
    "::ffff:127.0.0.1", "::ffff:169.254.169.254", "64:ff9b::7f00:1", "64:ff9b::a9fe:a9fe",
    # NOT unwrapped — refused because the standard library marks 6to4 (2002::/16) non-global, and the local-use NAT64
    # /48 because it is outside 2000::/3. If a future Python stops marking 6to4, this row is the alarm.
    "2002:7f00:1::", "2002:a9fe:a9fe::", "64:ff9b:1:a9fe:a9:fe00:808:808", "64:ff9b:1::1",
    # a cloud host's own service on a public address (Azure's WireServer)
    "168.63.129.16",
    # the ones `is_global` calls public: IPv4-compatible (::a.b.c.d), IPv4-translated (::ffff:0:a.b.c.d), site-local
    "::7f00:1", "::a00:1", "::a9fe:a9fe", "::ffff:0:7f00:1", "fec0::1",
]
PUBLIC = ["8.8.8.8", "1.1.1.1", "93.184.216.34", "2606:4700:4700::1111", "2001:4860:4860::8888",
          "64:ff9b::808:808", "::ffff:8.8.8.8"]


@pytest.mark.parametrize("literal", NOT_PUBLIC)
def test_an_address_that_leads_back_to_this_machine_or_its_network_is_refused(literal):
    assert not is_public_address(literal)


@pytest.mark.parametrize("literal", PUBLIC)
def test_a_public_host_is_still_reachable(literal):
    assert is_public_address(literal)


def test_a_name_is_not_an_address():
    with pytest.raises(ValueError):
        is_public_address("acme.example")
