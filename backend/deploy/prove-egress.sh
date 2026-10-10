#!/bin/bash
# DEPLOY.md step 9, "prove it on your host": the three proofs, run for you, PASS or FAIL, exit status 0 only if all pass.
#
#   cd backend/deploy && sudo ./prove-egress.sh        (root: it reads iptables counters)
#
# Run it AFTER `docker compose up -d` and after egress-firewall.sh (or its systemd unit) has been applied. It changes nothing:
# it opens connections from inside the app container, reads packet counters, and starts two throwaway containers on Phiuto's
# own networks. Rehearsed 2026-10-06 on Ubuntu 24.04.4 LTS and Debian 13 (Docker 29.8.2, arm64, in VMs): 9 passes on each, and
# with the DNS exception, the metadata rule, the private-range rule, the sync subnet's HTTPS-only jump or the whole firewall
# removed it reported FAIL (or refused to run) every time.
#
#   1. Names resolve in the app container and in the register-sync container (the sync subnet).
#      1b. When this host's resolver is a PRIVATE address, a container started with that resolver set explicitly (what a
#          compose `dns:` does) must also resolve: that is the case the DNS exception exists for. With Docker's default
#          resolver forwarding this proof is passed by the host's own address and says nothing about the exception (measured:
#          DEPLOY.md step 9), which is why 1b exists.
#   2. The cloud-metadata address is dropped BY THE RULE: the packet counter of the 169.254.0.0/16 DROP line rises. A timeout
#      alone proves nothing; on a host with no metadata service it times out with or without the firewall.
#   3. The public internet still answers (tcp/443), the sync subnet reaches tcp/443 but not tcp/80, and this host's own
#      default gateway (a private address) is no longer reachable from the app.
set -u
cd "$(dirname "$0")" || exit 90
[ "$(id -u)" -eq 0 ] || { echo "prove-egress: run as root (iptables counters)"; exit 2; }
PASS=0; FAILS=0; SKIPPED=""
ok()   { PASS=$((PASS+1)); printf '  PASS  %s\n' "$1"; }
bad()  { FAILS=$((FAILS+1)); printf '  FAIL  %s\n' "$1"; }
chk()  { if [ "$2" = "$3" ]; then ok "$1  [$2]"; else bad "$1  [expected $3, got $2]"; fi; }

docker compose ps --status running --services 2>/dev/null | grep -qx app || { echo "prove-egress: the app container is not running (docker compose up -d first)"; exit 2; }
iptables -w 5 -S PHIUTO-EGRESS >/dev/null 2>&1 || { echo "prove-egress: no PHIUTO-EGRESS chain: apply egress-firewall.sh first"; exit 2; }

# connect(host, port) from INSIDE a container: prints CONNECTED or the exception name. Three seconds.
PY_CONNECT='import socket, sys
try:
    socket.create_connection((sys.argv[1], int(sys.argv[2])), 3).close(); print("CONNECTED")
except Exception as e:
    print(type(e).__name__)'
PY_RESOLVE='import socket
try:
    print(socket.getaddrinfo("example.org", 443)[0][4][0])
except Exception as e:
    print("FAILED " + type(e).__name__)'
in_app()  { docker compose exec -T app python -c "$1" "${@:2}" < /dev/null 2>&1 | tail -1; }
in_sync() { docker compose run --rm --no-deps --entrypoint python register-sync -c "$1" "${@:2}" < /dev/null 2>&1 | tail -1; }
counter() { iptables -w 5 -nvxL PHIUTO-EGRESS 2>/dev/null | awk '$3=="DROP" && $9=="169.254.0.0/16" {print $1; exit}'; }
is_ip() { [[ "$1" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; }
private() { case "$1" in 10.*|192.168.*|169.254.*|100.6[4-9].*|100.[7-9][0-9].*|100.1[01][0-9].*|100.12[0-7].*) return 0 ;; 172.1[6-9].*|172.2[0-9].*|172.3[01].*) return 0 ;; esac; return 1; }

echo "== 1. names resolve"
r=$(in_app "$PY_RESOLVE"); is_ip "$r" && ok "app container resolves example.org  [$r]" || bad "app container cannot resolve names  [$r]"
r=$(in_sync "$PY_RESOLVE"); is_ip "$r" && ok "register-sync (sync subnet) resolves example.org  [$r]" || bad "register-sync cannot resolve names  [$r]"
RES=$(grep -E '^nameserver' /run/systemd/resolve/resolv.conf 2>/dev/null | head -1 | awk '{print $2}')
[ -n "$RES" ] || RES=$(grep -E '^nameserver' /etc/resolv.conf | head -1 | awk '{print $2}')
if [ -n "$RES" ] && private "$RES"; then
  NET=$(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' "$(docker compose ps -q app)" | awk '{print $1}')
  IMG=$(docker inspect -f '{{.Config.Image}}' "$(docker compose ps -q app)")
  r=$(docker run --rm --network "$NET" --dns "$RES" --entrypoint python "$IMG" -c "$PY_RESOLVE" < /dev/null 2>&1 | tail -1)
  is_ip "$r" && ok "1b. a container with this host's PRIVATE resolver $RES set explicitly still resolves  [$r]" \
             || bad "1b. a container with the private resolver $RES set explicitly cannot resolve: the DNS exception is missing  [$r]"
else
  SKIPPED="$SKIPPED 1b"
  echo "  --    1b. skipped: this host's resolver ${RES:-unknown} is not a private address, so no DNS exception is needed"
fi

echo "== 2. the metadata address is dropped by the rule"
b=$(counter); r=$(in_app "$PY_CONNECT" 169.254.169.254 80); a=$(counter)
[ "$r" = "CONNECTED" ] && bad "169.254.169.254:80 CONNECTED from the app container" || ok "169.254.169.254:80 from the app container did not connect  [$r]"
if [ -z "$a" ]; then bad "PHIUTO-EGRESS has no 169.254.0.0/16 DROP rule at all"
elif [ "$a" -gt "${b:-0}" ]; then ok "the 169.254.0.0/16 DROP counter rose  [$b -> $a packets]"
else bad "the 169.254.0.0/16 DROP counter did not rise  [$b -> $a]: a timeout alone proves nothing"; fi

echo "== 3. the rest of the rules"
chk "public 1.1.1.1:443 from the app container" "$(in_app "$PY_CONNECT" 1.1.1.1 443)" CONNECTED
GW=$(ip route | awk '/^default/ {print $3; exit}')
if [ -n "$GW" ] && private "$GW"; then
  r=$(in_app "$PY_CONNECT" "$GW" 22)
  case "$r" in TimeoutError|timeout) ok "this host's private gateway $GW:22 is dropped  [$r]" ;; *) bad "private gateway $GW:22 was reachable from the app container  [$r]" ;; esac
else
  SKIPPED="$SKIPPED gateway"
  echo "  --    gateway test skipped: the default gateway ${GW:-unknown} is not a private address"
fi
chk "sync subnet to 1.1.1.1:443" "$(in_sync "$PY_CONNECT" 1.1.1.1 443)" CONNECTED
r=$(in_sync "$PY_CONNECT" 1.1.1.1 80); case "$r" in TimeoutError|timeout) ok "sync subnet to 1.1.1.1:80 is dropped  [$r]" ;; *) bad "sync subnet reached 1.1.1.1:80  [$r]" ;; esac

echo
if [ -n "$SKIPPED" ]; then
  echo "RESULT: $PASS passed, $FAILS failed, skipped:$SKIPPED (not exercised on this host; an exit 0 does not cover them)"
else
  echo "RESULT: $PASS passed, $FAILS failed"
fi
[ "$FAILS" -eq 0 ]
