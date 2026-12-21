#!/usr/bin/env bash
#
# dev コンテナの egress を許可リスト方式に絞る（ADR-0001）。
#
# Claude Code には確認なしの操作を広く許しているため、万一おかしな操作をしても
# 外へ持ち出せる先を限る。postStartCommand から sudo で起動のたびに実行する
# （CDN の IP は変わるので、起動ごとに DNS を引き直す）。
#
# イメージに焼き込み、sudo はこのスクリプトだけに許す。ワークスペース側を
# 書き換えても効かないので、Claude が自分で制限を外すことはできない。
set -euo pipefail
IFS=$'\n\t'

ALLOWLIST=/usr/local/etc/firewall-allowlist.txt
IPSET=allowed-hosts

log() { printf '[firewall] %s\n' "$*"; }

# Docker の内部 DNS（127.0.0.11）は NAT ルールで成り立っている。
# 全ルールを消す前に退避して、後で戻す（消すと compose のサービス名が引けなくなる）。
DOCKER_DNS_RULES="$(iptables-save -t nat | grep '127\.0\.0\.11' || true)"

iptables -F
iptables -X
iptables -t nat -F
iptables -t nat -X
iptables -t mangle -F
iptables -t mangle -X
ipset destroy "$IPSET" 2>/dev/null || true

if [ -n "$DOCKER_DNS_RULES" ]; then
  iptables -t nat -N DOCKER_OUTPUT 2>/dev/null || true
  iptables -t nat -N DOCKER_POSTROUTING 2>/dev/null || true
  while IFS= read -r rule; do
    IFS=' ' read -r -a rule_args <<<"$rule"
    iptables -t nat "${rule_args[@]}"
  done <<<"$DOCKER_DNS_RULES"
fi

# DNS とループバックは、許可先を引くためにも常に必要。
iptables -A OUTPUT -p udp --dport 53 -j ACCEPT
iptables -A INPUT -p udp --sport 53 -j ACCEPT
iptables -A OUTPUT -p tcp --dport 53 -j ACCEPT
iptables -A INPUT -p tcp --sport 53 -j ACCEPT
iptables -A INPUT -i lo -j ACCEPT
iptables -A OUTPUT -o lo -j ACCEPT

ipset create "$IPSET" hash:net

# GitHub は IP レンジを公開しているので、ホスト名ではなくレンジで許可する
# （git / API / リリースのダウンロードが多数のホストに分かれているため）。
log "fetching GitHub IP ranges"
gh_meta="$(curl -fsS --max-time 15 https://api.github.com/meta)"
while IFS= read -r cidr; do
  ipset add "$IPSET" "$cidr" -exist
done < <(jq -r '(.web + .api + .git)[]' <<<"$gh_meta" | grep -v ':' | aggregate -q)

while IFS= read -r line; do
  host="${line%%#*}"
  host="$(tr -d '[:space:]' <<<"$host")"
  [ -n "$host" ] || continue
  ips="$(dig +short A "$host" | grep -E '^[0-9]+(\.[0-9]+){3}$' || true)"
  if [ -z "$ips" ]; then
    log "WARN: could not resolve $host (skipped)"
    continue
  fi
  while IFS= read -r ip; do
    ipset add "$IPSET" "$ip" -exist
  done <<<"$ips"
done <"$ALLOWLIST"

# compose ネットワーク（db など同じネットワークのサービス）には届く必要がある。
while IFS= read -r cidr; do
  log "allowing local network $cidr"
  iptables -A INPUT -s "$cidr" -j ACCEPT
  iptables -A OUTPUT -d "$cidr" -j ACCEPT
done < <(ip -o -f inet addr show | awk '$2 != "lo" {print $4}')

iptables -P INPUT DROP
iptables -P FORWARD DROP
iptables -P OUTPUT DROP
iptables -A INPUT -m state --state ESTABLISHED,RELATED -j ACCEPT
iptables -A OUTPUT -m state --state ESTABLISHED,RELATED -j ACCEPT
iptables -A OUTPUT -m set --match-set "$IPSET" dst -j ACCEPT
# DROP だとタイムアウトまで待たされるので、拒否は即座に返す。
iptables -A OUTPUT -j REJECT --reject-with icmp-admin-prohibited

# IPv6 は許可リストを持たないので全面的に閉じる（v4 の制限を v6 で迂回させないため）。
if command -v ip6tables >/dev/null 2>&1 && ip6tables -L >/dev/null 2>&1; then
  ip6tables -F
  ip6tables -A INPUT -i lo -j ACCEPT
  ip6tables -A OUTPUT -o lo -j ACCEPT
  ip6tables -P INPUT DROP
  ip6tables -P FORWARD DROP
  ip6tables -P OUTPUT DROP
fi

# 効いていることを確かめる。ここで失敗したらコンテナの起動を失敗させる
# （制限が掛かっていないのに掛かっているつもりで作業するのが一番危ないため）。
if curl -fsS --max-time 5 https://example.com >/dev/null 2>&1; then
  log "ERROR: example.com is reachable; firewall is not effective"
  exit 1
fi
if ! curl -fsS --max-time 10 https://api.github.com/zen >/dev/null 2>&1; then
  log "ERROR: api.github.com is not reachable; allowlist is broken"
  exit 1
fi
log "egress restricted to the allowlist"
