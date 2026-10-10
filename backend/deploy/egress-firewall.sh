#!/usr/bin/env bash
# egress-firewall.sh — stop Phiuto's containers from reaching private address space.
# Design spec §5.5; operator guide: backend/DEPLOY.md "Egress firewall".
#
# WHY
#   The app fetches URLs that clients and third-party web pages choose. Its gateway refuses
#   private, loopback and link-local addresses at the application layer, but it resolves a host
#   name and then connects, and a hostile DNS server can answer differently the second time
#   (DNS rebinding). Since 2026-09-29 the app pins its own page fetches (phiuto/egress.py: one lookup,
#   every answer public, the connection goes to that answer), so this is the SECOND layer, for whatever the
#   app's proxy does not carry. The network layer has no such gap either: whatever a name resolves to, packets from these
#   containers to the ranges below are dropped. The one that matters most is 169.254.169.254, the
#   cloud metadata service, which hands out the host's credentials to anything that can ask.
#
# WHAT IT DOES
#   Creates two chains in the filter table and sends to them — from Docker's DOCKER-USER chain —
#   ONLY packets whose SOURCE is one of Phiuto's compose subnets.
#
#   PHIUTO-EGRESS — every Phiuto subnet (edge, search, sync):
#     1. established / related                     -> RETURN   (replies to connections that were allowed)
#     2. destination inside Phiuto's own subnets   -> RETURN   (app <-> caddy, app <-> searxng)
#     3. udp/53 and tcp/53 to each of THIS HOST's DNS resolvers that sits inside a range of
#        rule 4                                    -> RETURN   (see DNS below; one /32 per resolver)
#     4. destination 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16   (RFC 1918)
#                    169.254.0.0/16                               (link-local: cloud metadata)
#                    127.0.0.0/8                                  (loopback)
#                    100.64.0.0/10                                (carrier-grade NAT / some VPC ranges)
#                    0.0.0.0/8                                    ("this network")
#                    192.0.0.0/24                                 (IETF protocol assignments)
#                    198.18.0.0/15                                (benchmarking)
#                    224.0.0.0/3                                  (multicast and reserved, broadcast included)
#                    — every range of BLOCK4 below, in its order  -> DROP
#     5. anything else (the public internet)       -> falls off the end, back to Docker's own rules
#
#   PHIUTO-EGRESS-PORTS — only the subnets in PHIUTO_HTTPS_ONLY_SUBNETS (default: `sync`, where
#   the register-sync sidecar downloads one file over HTTPS once a week):
#     1. established / related, tcp/443, udp/53, tcp/53   -> RETURN
#     2. anything else                                    -> DROP
#   A packet from such a subnet has to survive BOTH chains, in whichever order DOCKER-USER holds
#   the two jumps: each chain only returns or drops, so the order does not change the result.
#   This is a port filter, not a host filter: iptables cannot pin "the dataset host" without
#   pinning an address that host is free to change. That the sidecar fetches one fixed https URL
#   and follows no redirect is a property of phiuto/registers_se.py, not of this script.
#
#   With PHIUTO_SUBNETS6 set it does the same in ip6tables for every range of BLOCK6 below:
#   fc00::/7 (unique local), fe80::/10 (link-local), ::1/128 (loopback), ::/128 (unspecified),
#   ::ffff:0:0/96 (IPv4-mapped), 64:ff9b::/96 and 64:ff9b:1::/48 (NAT64, RFC 6052 and 8215),
#   2002::/16 (6to4) and ff00::/8 (multicast) — the last five can carry a packet to an IPv4
#   address. The compose file switches IPv6 off on every network, so by default there is no
#   IPv6 path and nothing to install; the script checks that and says so.
#
#   It only ever SUBTRACTS reachability: every verdict is RETURN or DROP, never ACCEPT, so it
#   cannot open anything Docker or your host firewall closed.
#
# DNS — why rule 3 exists
#   A container asks Docker's embedded resolver at 127.0.0.11. Where that resolver forwards the
#   query FROM depends on how the upstream was chosen. With an EXPLICIT dns server (a container
#   started with --dns, which is what a compose `dns:` does) the query leaves from the
#   CONTAINER's address (moby daemon/libnetwork/resolver.go, dialExtDNS — read 2026-09-21;
#   measured the same day in /proc/net/udp, and again 2026-10-06: resolution failed after 8 s
#   without rule 3 and answered at once with it). Such a query is forwarded traffic and goes
#   through DOCKER-USER. With the host's OWN resolvers (the default: docker-compose.yml sets no
#   `dns:`) Docker 29.8.2 on Ubuntu 24.04 and Debian 13 forwarded from the HOST's address, which
#   never passes DOCKER-USER (measured 2026-10-06 with tcpdump, the host's resolver a private,
#   non-loopback address: deleting rule 3 changed nothing). So where a service has its own `dns:`
#   that is a private or link-local address — a VPC resolver, a LAN router, a metadata address
#   that also answers DNS — rule 4 would cut name resolution for it, and with it every run and
#   every certificate renewal that depends on it. Other Docker versions were not tested, so the
#   rule stays for the default case too: it opens port 53 to one address the host already uses.
#   The script therefore reads the resolvers this host uses:
#       /etc/resolv.conf; /run/systemd/resolve/resolv.conf as well when the first names the
#       systemd-resolved stub 127.0.0.53 (Docker reads that file instead of the stub);
#       the "dns" list of /etc/docker/daemon.json; and PHIUTO_DNS.
#   For each one inside a blocked range it adds the two port-53 RETURN rules, and prints them.
#   Nothing else on that address is opened: port 80 on 169.254.169.254 stays dropped even where
#   the same address answers DNS. If a service in docker-compose.yml gets its own `dns:`, name
#   those addresses in PHIUTO_DNS — the script cannot see them.
#
# WHY IT MATCHES ON SOURCE
#   Traffic from the internet to Caddy's published ports is DNAT-ed before it reaches the FORWARD
#   chain, so there its destination is a 172.28.x.x container address. A rule that dropped
#   "anything to 172.16.0.0/12" without looking at the source would take the site offline.
#
# WHAT IT DOES NOT DO
#   - It never flushes a chain — not DOCKER-USER, not its own. Every rule is checked with -C and
#     added only if missing, so running it twice changes nothing. `--remove` deletes exactly the
#     rules it knows, one by one.
#   - It does not protect Phiuto's own containers from each other's subnets (rule 2). A rebinding
#     name that flips to SearXNG's address (172.28.1.x:8080 — no authentication, no limiter) or to
#     Caddy's is NOT dropped. No rule could tell that request from the app's own search queries:
#     same source, same destination, same port. What it buys an attacker is searches on your
#     SearXNG through the app's page reader — no secret and no personal data sit behind it.
#   - It does not cover packets from a container to the HOST's own addresses (the bridge gateway
#     172.28.0.1, the host's public IP). Those go through INPUT, not FORWARD/DOCKER-USER; your
#     host firewall (DEPLOY.md: only 22, 80, 443 open) decides about them.
#   - It does not survive a reboot by itself: iptables rules live in memory. Install
#     deploy/phiuto-egress.service so it runs after every Docker start.
#   - It does not notice a resolver that changes later (DHCP, a new VPC). The systemd unit re-runs
#     it at every Docker start; after a network change run it by hand. A DNS exception for an
#     address that is no longer a resolver is reported as a WARNING, never removed silently.
#
# WHAT IS AND IS NOT VERIFIED
#   Exercised in a privileged throwaway container whose network namespaces stood in for the host,
#   the containers, a private resolver, a metadata address and the internet; and, on 2026-10-06, on
#   two real hosts (Ubuntu 24.04.4 and Debian 13, arm64 virtual machines, Docker 29.8.2): the three
#   proofs of DEPLOY.md step 9, ufw together with the unit, a Docker restart and a real reboot all
#   passed (DEPLOY.md "Verified and not verified"). NOT seen: your provider's real resolver and
#   metadata service, x86-64, other Docker versions, IPv6 traffic. After installing it on the
#   server, run ./prove-egress.sh (or the three proofs of step 9 by hand).
#
# USAGE (as root)
#   ./egress-firewall.sh              apply (idempotent) and print the resulting chains
#   ./egress-firewall.sh --dry-run    print what would be run; needs no root, changes nothing
#   ./egress-firewall.sh --remove     delete exactly the rules this script adds
#
#   PHIUTO_SUBNETS="172.28.0.0/24 172.28.1.0/24 172.28.2.0/24"
#                                     the compose networks (edge, search, sync). Must equal
#                                     `networks:` in docker-compose.yml.
#   PHIUTO_HTTPS_ONLY_SUBNETS="172.28.2.0/24"
#                                     those of them that may only speak tcp/443 and DNS (sync).
#                                     Set it to "" to switch the port filter off.
#   PHIUTO_SUBNETS6="" PHIUTO_HTTPS_ONLY_SUBNETS6=""
#                                     the same for IPv6, if you enabled IPv6 on the networks.
#   PHIUTO_DNS=""                     extra resolver addresses, added to the detected ones.
#   PHIUTO_RESOLV_CONF=""             read this file INSTEAD of /etc/resolv.conf (and skip the
#                                     systemd-resolved lookup). For unusual hosts and for tests.
#   PHIUTO_DAEMON_JSON="/etc/docker/daemon.json"
#   PHIUTO_COMPOSE_PROJECT="phiuto"   used only to cross-check against `docker network inspect`.

set -euo pipefail

CHAIN="PHIUTO-EGRESS"
PORTS_CHAIN="PHIUTO-EGRESS-PORTS"
PARENT="DOCKER-USER"
SUBNETS4="${PHIUTO_SUBNETS:-172.28.0.0/24 172.28.1.0/24 172.28.2.0/24}"
SUBNETS6="${PHIUTO_SUBNETS6:-}"
# `-`, not `:-`: an explicitly empty value switches the port filter off
HTTPS_ONLY4="${PHIUTO_HTTPS_ONLY_SUBNETS-172.28.2.0/24}"
HTTPS_ONLY6="${PHIUTO_HTTPS_ONLY_SUBNETS6-}"
PROJECT="${PHIUTO_COMPOSE_PROJECT:-phiuto}"

# the six the host's own networks use, plus the ranges that are not the public internet either and that a stranger's name
# can point at (security plan egress-07): "this network" 0.0.0.0/8, IETF protocol assignments 192.0.0.0/24, the benchmark
# range 198.18.0.0/15, and multicast plus reserved space 224.0.0.0/3 (which holds the broadcast address)
BLOCK4=(10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16 127.0.0.0/8 100.64.0.0/10
        0.0.0.0/8 192.0.0.0/24 198.18.0.0/15 224.0.0.0/3)
# and the IPv6 counterparts of the same ideas: the unspecified address ::/128, IPv4-mapped ::ffff:0:0/96, the NAT64
# prefixes — the well-known 64:ff9b::/96 and the local-use 64:ff9b:1::/48 of RFC 8215 — and 6to4 2002::/16 (each can
# carry a packet to an IPv4 address inside the ranges above), and multicast ff00::/8
BLOCK6=(fc00::/7 fe80::/10 ::1/128 ::/128 ::ffff:0:0/96 64:ff9b::/96 64:ff9b:1::/48 2002::/16 ff00::/8)

MODE="apply"
DRY=0
WARNINGS=0
RESOLVERS=""

say()  { printf '%s\n' "$*"; }
warn() { printf 'WARNING: %s\n' "$*" >&2; WARNINGS=$((WARNINGS + 1)); }
die()  { printf 'egress-firewall: %s\n' "$*" >&2; exit 1; }

usage() { sed -n '2,/^set -euo pipefail$/p' "$0" | sed -e '$d' -e 's/^# \{0,1\}//'; }

for arg in "$@"; do
  case "$arg" in
    --dry-run)  DRY=1 ;;
    --remove)   MODE="remove" ;;
    -h|--help)  usage; exit 0 ;;
    *)          die "unknown argument: $arg (try --help)" ;;
  esac
done

if [ "$DRY" -eq 0 ] && [ "$(id -u)" -ne 0 ]; then
  die "must run as root (iptables needs it). Use --dry-run to see what it would do."
fi

# ── plumbing ─────────────────────────────────────────────────────────────────────────────────────
# $1 is always the binary: iptables or ip6tables. `-w 5` waits for the xtables lock instead of
# failing when dockerd happens to be editing its own rules at the same moment.

have_chain() { "$1" -w 5 -S "$2" >/dev/null 2>&1; }

# ensure <bin> <chain> <append|first|second> <rule spec...>
ensure() {
  local bin="$1" chain="$2" where="$3"; shift 3
  if [ "$DRY" -eq 1 ]; then
    say "  would ensure   $bin $chain [$where]: $*"
    return 0
  fi
  if "$bin" -w 5 -C "$chain" "$@" 2>/dev/null; then
    say "  already there  $bin $chain: $*"
    return 0
  fi
  case "$where" in
    append) "$bin" -w 5 -A "$chain" "$@" ;;
    first)  "$bin" -w 5 -I "$chain" 1 "$@" ;;
    second) "$bin" -w 5 -I "$chain" 2 "$@" ;;
  esac
  say "  added          $bin $chain [$where]: $*"
}

# ensure_chain <bin> <chain>
ensure_chain() {
  if [ "$DRY" -eq 1 ]; then
    say "  would create   $1 chain $2 (if missing)"
  elif ! have_chain "$1" "$2"; then
    "$1" -w 5 -N "$2"
    say "  created chain  $1 $2"
  fi
}

# drop_rule <bin> <chain> <rule spec...> — delete every copy of one known rule, nothing else.
drop_rule() {
  local bin="$1" chain="$2"; shift 2
  if [ "$DRY" -eq 1 ]; then
    say "  would delete   $bin $chain: $*"
    return 0
  fi
  local n=0
  while "$bin" -w 5 -C "$chain" "$@" 2>/dev/null; do
    "$bin" -w 5 -D "$chain" "$@"
    n=$((n + 1))
  done
  if [ "$n" -gt 0 ]; then say "  deleted ($n)    $bin $chain: $*"; else say "  not present    $bin $chain: $*"; fi
}

# drop_chain <bin> <chain> — -X succeeds only on an empty, unreferenced chain. Rules this script
# does not recognise (an earlier subnet choice, a hand edit) are left alone and reported.
drop_chain() {
  if [ "$DRY" -eq 1 ]; then
    say "  would delete   $1 chain $2 (only if it is empty and unreferenced)"
  elif ! have_chain "$1" "$2"; then
    say "  not present    $1 chain $2"
  elif "$1" -w 5 -X "$2" 2>/dev/null; then
    say "  deleted chain  $1 $2"
  else
    warn "$1: $2 still holds rules, or is still referenced, that this script did not create \
with the settings given now. Left in place. Inspect:  $1 -S $2 ;  $1 -S $PARENT"
  fi
}

show() {
  local bin="$1" c
  [ "$DRY" -eq 1 ] && return 0
  for c in "$PARENT" "$CHAIN" "$PORTS_CHAIN"; do
    say ""
    say "── $bin -S $c"
    "$bin" -w 5 -S "$c" 2>/dev/null || say "  (no such chain)"
  done
}

# ── this host's DNS resolvers ────────────────────────────────────────────────────────────────────
nameservers_in() {   # <file> — the addresses on its `nameserver` lines, IPv6 zone ids stripped
  [ -r "$1" ] || return 0
  sed -n 's/^[[:space:]]*nameserver[[:space:]]\{1,\}\([^[:space:]%]\{1,\}\).*$/\1/p' "$1"
}

daemon_dns() {       # the "dns" list of Docker's daemon.json ("dns-opts", "dns-search" do not match)
  local f="${PHIUTO_DAEMON_JSON:-/etc/docker/daemon.json}"
  [ -r "$f" ] || return 0
  tr -d ' \t\r\n' < "$f" | sed -n 's/.*"dns":\[\([^]]*\)\].*/\1/p' | tr ',' '\n' | tr -d '"'
}

detect_resolvers() { # one address per line, sorted, unique
  local main="${PHIUTO_RESOLV_CONF:-/etc/resolv.conf}" alt="/run/systemd/resolve/resolv.conf" ns extra
  ns="$(nameservers_in "$main")"
  if [ -z "${PHIUTO_RESOLV_CONF:-}" ]; then
    case "
$ns
" in *"
127.0.0.53
"*) ns="$ns
$(nameservers_in "$alt")" ;; esac
  fi
  extra="$(printf '%s' "${PHIUTO_DNS:-}" | tr ' ,' '\n\n')"
  printf '%s\n%s\n%s\n' "$ns" "$(daemon_dns)" "$extra" | sed '/^$/d' | sort -u
}

is_ipv4() {
  [[ "$1" =~ ^([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})$ ]] || return 1
  local o
  for o in "${BASH_REMATCH[@]:1}"; do [ "$((10#$o))" -le 255 ] || return 1; done
}

ip4_int() { local a b c d; IFS=. read -r a b c d <<<"$1"; echo $(( (10#$a << 24) | (10#$b << 16) | (10#$c << 8) | 10#$d )); }

ip4_canon() { local a b c d; IFS=. read -r a b c d <<<"$1"; echo "$((10#$a)).$((10#$b)).$((10#$c)).$((10#$d))"; }

in_cidr4() {         # <address> <network/bits>
  local bits="${2#*/}" mask
  mask=$(( bits == 0 ? 0 : (0xFFFFFFFF << (32 - bits)) & 0xFFFFFFFF ))
  [ $(( $(ip4_int "$1") & mask )) -eq $(( $(ip4_int "${2%/*}") & mask )) ]
}

# dns_exceptions <4|6> — the resolvers the DROP rules would cut off, one per line, with prefix length
dns_exceptions() {
  local fam="$1" r b
  for r in $RESOLVERS; do
    if [ "$fam" = 4 ]; then
      is_ipv4 "$r" || continue
      if in_cidr4 "$r" 127.0.0.0/8; then continue; fi     # host loopback: dockerd dials it from the host
      for b in "${BLOCK4[@]}"; do
        if in_cidr4 "$r" "$b"; then printf '%s/32\n' "$(ip4_canon "$r")"; break; fi
      done
    else
      case "$r" in *:*) ;; *) continue ;; esac
      r="$(printf '%s' "$r" | tr 'A-F' 'a-f')"
      case "$r" in fc*|fd*) printf '%s/128\n' "$r" ;; esac  # unique local. fe80:: needs a zone a container does not have
    fi
  done
}

# existing_dns <bin> — "<address/len> <proto>" for every DNS exception now in the chain
existing_dns() {
  "$1" -w 5 -S "$CHAIN" 2>/dev/null | sed -n \
    -e "s/^-A $CHAIN -d \([^ ]*\) -p udp .*--dport 53 -j RETURN\$/\1 udp/p" \
    -e "s/^-A $CHAIN -d \([^ ]*\) -p tcp .*--dport 53 -j RETURN\$/\1 tcp/p"
}

report_resolvers() {
  local r
  if [ -z "$RESOLVERS" ]; then
    warn "no DNS resolver found for this host (looked in ${PHIUTO_RESOLV_CONF:-/etc/resolv.conf}, \
/run/systemd/resolve/resolv.conf, ${PHIUTO_DAEMON_JSON:-/etc/docker/daemon.json}, PHIUTO_DNS). If the \
containers' resolver is a private address, name resolution will stop. Set PHIUTO_DNS."
    return 0
  fi
  for r in $RESOLVERS; do
    if is_ipv4 "$r"; then
      if in_cidr4 "$r" 127.0.0.0/8; then
        say "  $r — host loopback: dockerd reaches it from the host, not through $PARENT. Nothing to add."
      else
        # a `case`, not `... | grep -q`: under pipefail a writer killed by SIGPIPE reads as "no match"
        case " $(printf '%s ' $(dns_exceptions 4))" in
          *" $(ip4_canon "$r")/32 "*)
            say "  $r — INSIDE a blocked range: port 53 to it is excepted (udp + tcp). Nothing else on it is." ;;
          *)
            say "  $r — public: not touched by the DROP rules." ;;
        esac
      fi
    else
      case "$r" in
        *:*) say "  $r — IPv6: matters only with PHIUTO_SUBNETS6 set." ;;
        *)   warn "resolver entry '$r' is neither an IPv4 nor an IPv6 address — ignored." ;;
      esac
    fi
  done
}

# ── apply / remove for one address family ────────────────────────────────────────────────────────
# apply_family <bin> <4|6> <subnets> <https-only subnets> <blocked ranges...>
apply_family() {
  local bin="$1" fam="$2" subnets="$3" https_only="$4"; shift 4
  local blocks=("$@") s b r wanted

  if [ "$DRY" -eq 0 ]; then
    command -v "$bin" >/dev/null 2>&1 || die "$bin not found. Install the iptables package."
    have_chain "$bin" "$PARENT" || die "$bin: chain $PARENT does not exist. Is the Docker daemon running, \
and is it using its iptables backend? This script does not create $PARENT."
  fi
  for s in $https_only; do
    case " $subnets " in
      *" $s "*) : ;;
      *) warn "$s is in the HTTPS-only list but not in the subnet list: it gets no jump into $CHAIN, so \
private ranges are NOT dropped for it. Add it to PHIUTO_SUBNETS${fam/4/}." ;;
    esac
  done

  ensure_chain "$bin" "$CHAIN"
  # 1. replies first — position 1, so a later run that adds a rule cannot land above it
  ensure "$bin" "$CHAIN" first -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
  # 2. our own networks — inserted at position 2, i.e. always ABOVE the DROP rules, even when a
  #    subnet is added on a later run
  for s in $subnets; do
    ensure "$bin" "$CHAIN" second -d "$s" -j RETURN
  done
  # 3. DNS to this host's resolvers where a DROP rule would cut it — position 2 as well
  wanted="$(dns_exceptions "$fam")"
  for r in $wanted; do
    ensure "$bin" "$CHAIN" second -d "$r" -p udp --dport 53 -j RETURN
    ensure "$bin" "$CHAIN" second -d "$r" -p tcp --dport 53 -j RETURN
  done
  # 4. the private ranges — appended, so they stay below the RETURNs
  for b in "${blocks[@]}"; do
    ensure "$bin" "$CHAIN" append -d "$b" -j DROP
  done

  # the port filter: every RETURN is inserted at the top, the one DROP is appended, so the DROP
  # is last whatever the history of the chain
  if [ -n "$https_only" ]; then
    ensure_chain "$bin" "$PORTS_CHAIN"
    ensure "$bin" "$PORTS_CHAIN" first -p tcp --dport 53 -j RETURN
    ensure "$bin" "$PORTS_CHAIN" first -p udp --dport 53 -j RETURN
    ensure "$bin" "$PORTS_CHAIN" first -p tcp --dport 443 -j RETURN
    ensure "$bin" "$PORTS_CHAIN" first -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
    ensure "$bin" "$PORTS_CHAIN" append -j DROP
  fi

  # last of all, the jumps from DOCKER-USER: a chain is complete before any packet enters it
  for s in $https_only; do
    ensure "$bin" "$PARENT" first -s "$s" -j "$PORTS_CHAIN"
  done
  for s in $subnets; do
    ensure "$bin" "$PARENT" first -s "$s" -j "$CHAIN"
  done

  [ "$DRY" -eq 1 ] && return 0

  # a jump left behind from an earlier subnet choice would silently keep filtering that range
  local line src
  while IFS= read -r line; do
    src="$(printf '%s\n' "$line" | sed -n 's/.* -s \([^ ]*\) .*/\1/p')"
    case "$line" in
      *"-j $CHAIN")
        case " $subnets " in
          *" $src "*) : ;;
          *) warn "$bin $PARENT has a jump to $CHAIN for $src, which is not in the subnets given now. \
Remove it by hand if it is stale:  $bin -D $PARENT -s $src -j $CHAIN" ;;
        esac ;;
      *"-j $PORTS_CHAIN")
        case " $https_only " in
          *" $src "*) : ;;
          *) warn "$bin $PARENT has a jump to $PORTS_CHAIN for $src, which is not in the HTTPS-only subnets \
given now. That subnet can still only speak tcp/443 and DNS. Remove it by hand if it is stale:  \
$bin -D $PARENT -s $src -j $PORTS_CHAIN" ;;
        esac ;;
    esac
  done < <("$bin" -w 5 -S "$PARENT")

  # a DNS exception for an address that is no longer a resolver is a small hole nobody needs.
  # IPv4 only: ip6tables may print an IPv6 address in another spelling than resolv.conf does.
  if [ "$fam" = 4 ]; then
    local addr proto
    while read -r addr proto; do
      [ -n "$addr" ] || continue
      case " $(printf '%s ' $wanted)" in
        *" $addr "*) : ;;
        *) warn "$CHAIN excepts $proto/53 to $addr, which is not one of this host's resolvers now. \
Remove it by hand if it is stale:  $bin -D $CHAIN -d $addr -p $proto --dport 53 -j RETURN" ;;
      esac
    done < <(existing_dns "$bin")
  fi
}

# remove_family <bin> <subnets> <https-only subnets> <blocked ranges...>
remove_family() {
  local bin="$1" subnets="$2" https_only="$3"; shift 3
  local blocks=("$@") s b addr proto

  if [ "$DRY" -eq 0 ]; then
    command -v "$bin" >/dev/null 2>&1 || { say "  $bin not found — nothing to remove"; return 0; }
    if ! have_chain "$bin" "$CHAIN" && ! have_chain "$bin" "$PORTS_CHAIN"; then
      say "  $bin: no $CHAIN and no $PORTS_CHAIN chain — nothing to remove"; return 0
    fi
  fi
  # jumps first: no packet may enter a half-dismantled chain
  if [ "$DRY" -eq 1 ] || have_chain "$bin" "$PARENT"; then
    for s in $subnets; do drop_rule "$bin" "$PARENT" -s "$s" -j "$CHAIN"; done
    for s in $https_only; do drop_rule "$bin" "$PARENT" -s "$s" -j "$PORTS_CHAIN"; done
  fi
  if [ "$DRY" -eq 1 ] || have_chain "$bin" "$CHAIN"; then
    for b in "${blocks[@]}"; do drop_rule "$bin" "$CHAIN" -d "$b" -j DROP; done
    if [ "$DRY" -eq 1 ]; then
      say "  would delete   $bin $CHAIN: every '-d <resolver> -p udp|tcp --dport 53 -j RETURN' it holds"
    else
      while read -r addr proto; do
        [ -n "$addr" ] || continue
        drop_rule "$bin" "$CHAIN" -d "$addr" -p "$proto" --dport 53 -j RETURN
      done < <(existing_dns "$bin")
    fi
    for s in $subnets; do drop_rule "$bin" "$CHAIN" -d "$s" -j RETURN; done
    drop_rule "$bin" "$CHAIN" -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
    drop_chain "$bin" "$CHAIN"
  fi
  if [ "$DRY" -eq 1 ] || have_chain "$bin" "$PORTS_CHAIN"; then
    drop_rule "$bin" "$PORTS_CHAIN" -j DROP
    drop_rule "$bin" "$PORTS_CHAIN" -p tcp --dport 443 -j RETURN
    drop_rule "$bin" "$PORTS_CHAIN" -p udp --dport 53 -j RETURN
    drop_rule "$bin" "$PORTS_CHAIN" -p tcp --dport 53 -j RETURN
    drop_rule "$bin" "$PORTS_CHAIN" -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
    drop_chain "$bin" "$PORTS_CHAIN"
  fi
}

# ── cross-check against the real compose networks (read-only; skipped when docker is absent) ────
check_networks() {
  command -v docker >/dev/null 2>&1 || { say "  docker CLI not found — subnets not cross-checked"; return 0; }
  local net real v6 s found
  for net in "${PROJECT}_edge" "${PROJECT}_search" "${PROJECT}_sync"; do
    real="$(docker network inspect -f '{{range .IPAM.Config}}{{.Subnet}} {{end}}' "$net" 2>/dev/null)" || {
      say "  network $net does not exist yet — subnets not cross-checked (run this again after the first \`docker compose up\`)"
      continue
    }
    for s in $real; do
      found=0
      case " $SUBNETS4 $SUBNETS6 " in *" $s "*) found=1 ;; esac
      if [ "$found" -eq 1 ]; then
        say "  network $net uses $s — covered"
      else
        warn "network $net uses $s, which is NOT in PHIUTO_SUBNETS / PHIUTO_SUBNETS6. Its containers are NOT filtered."
      fi
    done
    v6="$(docker network inspect -f '{{.EnableIPv6}}' "$net" 2>/dev/null || true)"
    if [ "$v6" = "true" ] && [ -z "$SUBNETS6" ]; then
      warn "network $net has IPv6 enabled but PHIUTO_SUBNETS6 is empty: IPv6 egress from it is NOT filtered."
    fi
  done
}

# ── main ─────────────────────────────────────────────────────────────────────────────────────────
say "egress-firewall: mode=$MODE dry-run=$DRY"
say "  IPv4 subnets:            $SUBNETS4"
say "  IPv4 HTTPS-only subnets: ${HTTPS_ONLY4:-(none - the port filter is off)}"
say "  IPv6 subnets:            ${SUBNETS6:-(none - IPv6 is off on the compose networks)}"
if [ "$DRY" -eq 0 ]; then
  say "  $(iptables --version 2>/dev/null || echo 'iptables: not found')"
fi
say ""

if [ "$MODE" = "apply" ]; then
  RESOLVERS="$(detect_resolvers)"
  say "This host's DNS resolvers:"
  report_resolvers
  say "IPv4:"
  apply_family iptables 4 "$SUBNETS4" "$HTTPS_ONLY4" "${BLOCK4[@]}"
  say "IPv6:"
  if [ -n "$SUBNETS6" ]; then
    apply_family ip6tables 6 "$SUBNETS6" "$HTTPS_ONLY6" "${BLOCK6[@]}"
  else
    say "  skipped — no IPv6 subnet given. The compose file sets enable_ipv6: false on every network,"
    say "  so their containers have no IPv6 route. If you enable IPv6 there, set PHIUTO_SUBNETS6 and re-run."
  fi
  say "Cross-check:"
  if [ "$DRY" -eq 1 ]; then say "  skipped in --dry-run"; else check_networks; fi
else
  say "IPv4:"
  remove_family iptables "$SUBNETS4" "$HTTPS_ONLY4" "${BLOCK4[@]}"
  say "IPv6:"
  if [ -n "$SUBNETS6" ]; then
    remove_family ip6tables "$SUBNETS6" "$HTTPS_ONLY6" "${BLOCK6[@]}"
  else
    say "  skipped — no IPv6 subnet given, so none was ever installed by this configuration"
  fi
fi

show iptables
if [ -n "$SUBNETS6" ]; then show ip6tables; fi

say ""
if [ "$WARNINGS" -gt 0 ]; then
  say "egress-firewall: finished with $WARNINGS warning(s) — read them; exiting 3 so a systemd unit shows it."
  exit 3
fi
if [ "$DRY" -eq 1 ]; then
  say "egress-firewall: dry run — nothing was changed."
elif [ "$MODE" = "apply" ]; then
  say "egress-firewall: rules are in place. They do not survive a reboot — see deploy/phiuto-egress.service."
else
  say "egress-firewall: rules removed."
fi
