#!/bin/bash
# Packet-flow proof of backend/deploy/egress-firewall.sh WITHOUT a server (docs: DEPLOY.md step 9, "rehearse it first").
#
# Run from backend/deploy, on any machine with Docker (Linux kernel in a VM is fine; macOS Docker Desktop works):
#
#   docker run --rm --cap-add NET_ADMIN --cap-add SYS_ADMIN --security-opt seccomp=unconfined \
#     --security-opt apparmor=unconfined --sysctl net.ipv4.ip_forward=1 \
#     -v "$PWD/egress-firewall.sh:/fw.sh:ro" -v "$PWD/firewall-flow-test.sh:/t.sh:ro" \
#     python:3.13-slim-trixie@sha256:8d9d0b8bcf6506481eae4907c18f5e3e7902e629f5f6d684f9e7c32e85e3ddf0 bash /t.sh
#
# (that is the digest `backend/Dockerfile` pins; it installs iproute2 and iptables from the Debian archive inside the
# throwaway container, so it needs network access, and it touches nothing outside the container's own network namespace).
#
# What it builds, inside that one container: the container is the Docker "host" (it routes and owns DOCKER-USER); child
# network namespaces are Phiuto's three compose subnets (172.28.0.0/24 app, .1.0/24 searxng, .2.0/24 sync), a CONTROL
# subnet the firewall does not name (172.29.0.0/24), and a "world" that owns a fake cloud-metadata address
# (169.254.169.254), a private resolver (10.0.0.53), a private host (10.99.0.2) and a public address (203.0.113.10).
# It first proves every path works WITHOUT the firewall (or the test proves nothing), applies the real script, and then
# checks the three proofs of DEPLOY step 9: (1) names still resolve through a private resolver, with a mutation that
# removes the DNS exception and must see DNS fail, (2) the metadata address is dropped BY THE RULE (its packet counter
# rises) while the control subnet still reaches it, (3) the public internet still answers. Also: RFC 1918 is dropped,
# Phiuto's own subnets pass, the sync subnet may only speak tcp/443 and DNS, port 80 on the metadata address stays dropped
# even where that address IS the resolver, and --remove puts DOCKER-USER back as it was.
#
# Its resolver proof models a query that leaves from a CONTAINER's address, the explicit-`dns:` case; Docker's default
# resolver forwarded from the host's address instead on the real hosts of 2026-10-06 (DEPLOY.md step 9).
#
# What it does NOT prove: Docker's own bridge and NAT rules, the real host's resolver, IPv6, nftables-vs-legacy
# differences on your distribution, or a reboot (the systemd unit). Exit 0 = every check passed.
set -u
# This script rewrites /etc/resolv.conf, sets sysctls and edits DOCKER-USER: on a real Docker host it would break the
# host's resolver and its live PHIUTO-EGRESS rules. Refuse anywhere but a container (Docker and Podman both leave a marker).
if [ ! -f /.dockerenv ] && [ ! -f /run/.containerenv ]; then
  echo "refusing: run this inside the throwaway container (see the header), never on a host" >&2
  exit 2
fi
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null 2>&1 && apt-get install -y -qq iproute2 iptables >/dev/null 2>&1 || { echo "apt failed"; exit 9; }
echo "kernel: $(uname -r)   $(iptables --version)"

# ---------------------------------------------------------------- the two helper programs
cat > /srv.py <<'PY'
import socket, sys, threading
def tcp(port):
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("0.0.0.0", port)); s.listen(16)
    while True:
        c, _ = s.accept()
        try:
            c.settimeout(2); d = c.recv(16); c.sendall(d or b"x")
        except Exception:
            pass
        c.close()
def udp(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("0.0.0.0", port))
    while True:
        d, a = s.recvfrom(512); s.sendto(d, a)
for p in sys.argv[1:]:
    port = int(p[1:])
    threading.Thread(target=(tcp if p[0] == "t" else udp), args=(port,), daemon=True).start()
threading.Event().wait()
PY
cat > /c.py <<'PY'
import socket, sys
proto, host, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
try:
    if proto == "tcp":
        s = socket.create_connection((host, port), timeout=3); s.sendall(b"hi"); s.settimeout(3); s.recv(8); s.close()
    else:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(3); s.sendto(b"ping", (host, port)); s.recvfrom(64)
    print("OK")
except Exception as e:
    print("FAIL", type(e).__name__)
PY

# ---------------------------------------------------------------- topology
sysctl -qw net.ipv4.ip_forward=1 net.ipv4.conf.all.rp_filter=0 net.ipv4.conf.default.rp_filter=0 2>/dev/null
mk() {   # ns  root-if  ns-if  root-addr  ns-addr
  ip netns add "$1" && ip link add "$2" type veth peer name "$3" && ip link set "$3" netns "$1" \
  && ip addr add "$4/24" dev "$2" && ip link set "$2" up \
  && ip netns exec "$1" ip addr add "$5/24" dev "$3" && ip netns exec "$1" ip link set "$3" up \
  && ip netns exec "$1" ip link set lo up && ip netns exec "$1" ip route add default via "$4"
}
mk app   v-app a0 172.28.0.1 172.28.0.10 || { echo "namespace setup failed (need SYS_ADMIN)"; exit 8; }
mk searx v-sx  s0 172.28.1.1 172.28.1.10
mk sync  v-sy  y0 172.28.2.1 172.28.2.10
mk other v-ot  o0 172.29.0.1 172.29.0.10        # the CONTROL: a subnet the firewall does not name
ip netns add world && ip link add v-w type veth peer name w0 && ip link set w0 netns world
ip addr add 10.99.0.1/24 dev v-w && ip link set v-w up
ip netns exec world ip addr add 10.99.0.2/24 dev w0 && ip netns exec world ip link set w0 up && ip netns exec world ip link set lo up
for a in 169.254.169.254 203.0.113.10 10.0.0.53; do
  ip netns exec world ip addr add "$a/32" dev lo && ip route add "$a/32" via 10.99.0.2
done
ip netns exec world ip route add 172.28.0.0/16 via 10.99.0.1
ip netns exec world ip route add 172.29.0.0/24 via 10.99.0.1
ip netns exec world sysctl -qw net.ipv4.conf.all.rp_filter=0 2>/dev/null
# what Docker does on a real host: FORWARD consults DOCKER-USER first, which ends in RETURN
iptables -N DOCKER-USER && iptables -A DOCKER-USER -j RETURN && iptables -I FORWARD 1 -j DOCKER-USER

ip netns exec world python3 /srv.py t80 t443 t53 u53 &
ip netns exec searx python3 /srv.py t8080 &
sleep 1

PASS=0; FAILS=0
t() {   # description  expected(OK|FAIL)  namespace  proto  host  port
  local out got; out=$(ip netns exec "$3" python3 /c.py "$4" "$5" "$6")
  case "$out" in OK*) got=OK ;; *) got=FAIL ;; esac
  if [ "$got" = "$2" ]; then PASS=$((PASS+1)); echo "  PASS  $1   [$out]"; else FAILS=$((FAILS+1)); echo "  FAIL* $1   expected $2, got [$out]"; fi
}
dropped() { iptables -L PHIUTO-EGRESS -n -v -x 2>/dev/null | awk '$3=="DROP" && $9=="169.254.0.0/16" {print $1; exit}'; }

echo
echo "== 0. harness check, firewall NOT applied: every path must work, or the test proves nothing"
t "app    -> metadata 169.254.169.254 tcp/80" OK app tcp 169.254.169.254 80
t "app    -> private resolver 10.0.0.53 udp/53" OK app udp 10.0.0.53 53
t "app    -> private host 10.99.0.2 tcp/80" OK app tcp 10.99.0.2 80
t "app    -> public 203.0.113.10 tcp/443" OK app tcp 203.0.113.10 443
t "sync   -> public 203.0.113.10 tcp/80" OK sync tcp 203.0.113.10 80
t "other  -> metadata 169.254.169.254 tcp/80" OK other tcp 169.254.169.254 80
[ "$FAILS" -eq 0 ] || { echo "HARNESS BROKEN"; exit 7; }

echo
echo "== 1. apply the script, with this host's resolver being a PRIVATE address (like a VPC resolver)"
echo "nameserver 10.0.0.53" > /etc/resolv.conf
bash /fw.sh > /tmp/fw1.txt 2>&1; echo "  script exit=$?   rules added: $(grep -c -E '^  added' /tmp/fw1.txt)"
grep -i -E "resolver" /tmp/fw1.txt | head -4 | sed 's/^/  | /'

echo
echo "== 2. proof of DEPLOY step 9 no. 2: the metadata address is dropped BY THE RULE (packet counter), not by absence of a service"
b=$(dropped)
t "app    -> metadata 169.254.169.254 tcp/80  is dropped" FAIL app tcp 169.254.169.254 80
a=$(dropped)
if [ "${a:-0}" -gt "${b:-0}" ]; then PASS=$((PASS+1)); echo "  PASS  the 169.254.0.0/16 DROP counter rose: $b -> $a packets"; else FAILS=$((FAILS+1)); echo "  FAIL* the counter did not rise: $b -> $a"; fi
t "other  -> metadata 169.254.169.254 tcp/80  (control: same address, a subnet outside the firewall)" OK other tcp 169.254.169.254 80

echo
echo "== 3. proof no. 3: the public internet still answers"
t "app    -> public 203.0.113.10 tcp/443" OK app tcp 203.0.113.10 443
t "app    -> public 203.0.113.10 tcp/80" OK app tcp 203.0.113.10 80
t "searx  -> public 203.0.113.10 tcp/443" OK searx tcp 203.0.113.10 443

echo
echo "== 4. the other blocked ranges, and Phiuto's own subnets"
t "app    -> private host 10.99.0.2 tcp/80 (RFC 1918)" FAIL app tcp 10.99.0.2 80
t "app    -> its sibling on another Phiuto subnet 172.28.1.10 tcp/8080" OK app tcp 172.28.1.10 8080
t "other  -> private host 10.99.0.2 tcp/80 (control)" OK other tcp 10.99.0.2 80

echo
echo "== 5. proof no. 1: names still resolve in every container (the DNS exception for a private resolver)"
t "app    -> resolver 10.0.0.53 udp/53" OK app udp 10.0.0.53 53
t "app    -> resolver 10.0.0.53 tcp/53" OK app tcp 10.0.0.53 53
t "sync   -> resolver 10.0.0.53 udp/53" OK sync udp 10.0.0.53 53
t "app    -> resolver address but tcp/80 is still dropped" FAIL app tcp 10.0.0.53 80
echo "  -- mutation: remove the exception rules; DNS must then FAIL, or the exception proves nothing"
iptables -S PHIUTO-EGRESS | grep -E -- '-d 10\.0\.0\.53/32 .*--dport 53 .*-j RETURN' | sed 's/^-A /-D /' | while read -r r; do iptables $r; done
t "app    -> resolver 10.0.0.53 udp/53 WITHOUT the exception" FAIL app udp 10.0.0.53 53
bash /fw.sh > /tmp/fw1b.txt 2>&1
t "app    -> resolver 10.0.0.53 udp/53 after re-applying the script" OK app udp 10.0.0.53 53

echo
echo "== 6. the sync subnet (172.28.2.0/24) may only speak tcp/443 and DNS"
t "sync   -> public 203.0.113.10 tcp/443" OK sync tcp 203.0.113.10 443
t "sync   -> public 203.0.113.10 tcp/80" FAIL sync tcp 203.0.113.10 80
t "sync   -> its sibling 172.28.1.10 tcp/8080 (not 443/53)" FAIL sync tcp 172.28.1.10 8080

echo
echo "== 7. 'port 80 on 169.254.169.254 stays dropped even where that address IS the resolver'"
bash /fw.sh --remove > /tmp/fw2.txt 2>&1; echo "nameserver 169.254.169.254" > /etc/resolv.conf
bash /fw.sh > /tmp/fw3.txt 2>&1
t "app    -> metadata-as-resolver udp/53" OK app udp 169.254.169.254 53
t "app    -> metadata-as-resolver tcp/80 (the credentials door)" FAIL app tcp 169.254.169.254 80

echo
echo "== 8. --remove puts everything back"
bash /fw.sh --remove > /tmp/fw4.txt 2>&1; echo "  remove exit=$?"
t "app    -> metadata 169.254.169.254 tcp/80 after --remove" OK app tcp 169.254.169.254 80
iptables -S DOCKER-USER | sed 's/^/  | /'

echo
echo "RESULT: $PASS passed, $FAILS failed"
[ "$FAILS" -eq 0 ]
