#!/usr/bin/env bash
# Phase 0: read-only host check. Changes nothing except writing a log to ./logs.
# Compatible with the old Bash 3.2 that ships with macOS, and with Linux.
# Exit code: 0 = no FAIL lines, 1 = at least one FAIL.
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG_DIR="$ROOT/logs"
mkdir -p "$LOG_DIR" || { echo "FAIL cannot create $LOG_DIR"; exit 1; }
LOG="$LOG_DIR/00-preflight-$(date +%Y%m%d-%H%M%S).log"
: > "$LOG" || { echo "FAIL cannot write $LOG"; exit 1; }

FAILS=0; WARNS=0
say()  { printf '%s\n' "$*" | tee -a "$LOG"; }
pass() { say "PASS  $*"; }
warn() { say "WARN  $*"; WARNS=$((WARNS + 1)); }
fail() { say "FAIL  $*"; FAILS=$((FAILS + 1)); }
info() { say "INFO  $*"; }

# run_limited SECONDS COMMAND...  (macOS has no "timeout" command)
run_limited() {
  local secs="$1" out pid waited=0 rc
  shift
  out="$(mktemp "${TMPDIR:-/tmp}/preflight.XXXXXX")" || return 1
  "$@" > "$out" 2>&1 < /dev/null &
  pid=$!
  while kill -0 "$pid" 2>/dev/null; do
    if [ "$waited" -ge "$secs" ]; then
      kill "$pid" 2>/dev/null
      wait "$pid" 2>/dev/null
      rm -f "$out"
      echo "timed out after ${secs}s"
      return 124
    fi
    sleep 1
    waited=$((waited + 1))
  done
  wait "$pid"; rc=$?
  cat "$out"; rm -f "$out"
  return "$rc"
}

say "== zero-bill-cloud preflight =="
info "time: $(date '+%Y-%m-%d %H:%M:%S %z')"

say ""; say "-- Host"
OS="$(uname -s)"; ARCH="$(uname -m)"
case "$OS" in
  Darwin)
    pass "os: macOS $(sw_vers -productVersion 2>/dev/null)"
    RAM_BYTES="$(sysctl -n hw.memsize 2>/dev/null)"
    CPUS="$(sysctl -n hw.ncpu 2>/dev/null)"
    info "swap: $(sysctl -n vm.swapusage 2>/dev/null)"
    ;;
  Linux)
    pass "os: Linux $(uname -r)"
    RAM_BYTES="$(awk '/^MemTotal:/ {printf "%.0f", $2 * 1024}' /proc/meminfo)"
    CPUS="$(getconf _NPROCESSORS_ONLN)"
    ;;
  *) fail "os: $OS is not supported"; RAM_BYTES=0; CPUS=0 ;;
esac

case "$ARCH" in
  arm64|aarch64) pass "cpu architecture: arm64" ;;
  x86_64|amd64)  pass "cpu architecture: amd64" ;;
  *)             fail "cpu architecture: $ARCH is not supported" ;;
esac

RAM_GB=$(( (${RAM_BYTES:-0} + 536870912) / 1073741824 ))
VM_GB=$((RAM_GB / 2)); [ "$VM_GB" -gt 10 ] && VM_GB=10
if [ "$VM_GB" -ge 6 ]; then pass "ram: ${RAM_GB} GB, container VM target ${VM_GB} GB"
elif [ "$VM_GB" -ge 4 ]; then warn "ram: ${RAM_GB} GB, ${VM_GB} GB for the VM: add the lab one layer at a time"
else fail "ram: ${RAM_GB} GB, only ${VM_GB} GB for the VM: too small for this design"; fi

if [ "${CPUS:-0}" -ge 8 ]; then pass "cpus: $CPUS"
elif [ "${CPUS:-0}" -ge 4 ]; then warn "cpus: $CPUS, startup will be slow"
else fail "cpus: ${CPUS:-0}, need at least 4"; fi

FREE_GB="$(df -Pk "$HOME" | awk 'NR==2 {printf "%d", $4 / 1048576}')"
if [ "${FREE_GB:-0}" -ge 60 ]; then pass "free disk: ${FREE_GB} GB"
elif [ "${FREE_GB:-0}" -ge 35 ]; then warn "free disk: ${FREE_GB} GB, 60 GB is comfortable"
else fail "free disk: ${FREE_GB:-0} GB, need at least 35 GB"; fi

say ""; say "-- Ports (localhost)"
for entry in 4566:Floci 6500:Floci-EKS 3000:Forgejo 3001:Grafana 8088:dashboard; do
  port="${entry%%:*}"; name="${entry#*:}"
  if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
    owner=""
    if command -v lsof >/dev/null 2>&1; then
      owner="$(run_limited 10 lsof -nP -iTCP:"$port" -sTCP:LISTEN | awk 'NR==2 {print $1}')"
    fi
    warn "port $port ($name) is in use by: ${owner:-unknown process}"
  else
    pass "port $port ($name) is free"
  fi
done

say ""; say "-- Tools"
MISSING=""
check_tool() {
  local name="$1" out
  shift
  if ! command -v "$name" >/dev/null 2>&1; then
    warn "$name: not installed"; MISSING="$MISSING $name"; return
  fi
  if out="$(run_limited 15 "$@")"; then
    pass "$name: $(printf '%s\n' "$out" | awk 'NF {print; exit}')"
  else
    warn "$name: installed, but its version check failed"
  fi
}
check_tool git git --version
check_tool make make --version
check_tool curl curl --version
check_tool openssl openssl version
check_tool jq jq --version
check_tool docker docker --version
[ "$OS" = Darwin ] && check_tool colima colima version
check_tool tofu tofu version
check_tool aws aws --version
check_tool kubectl kubectl version --client
check_tool helm helm version --short
check_tool flux flux --version

say ""; say "-- Container engine"
if command -v docker >/dev/null 2>&1; then
  info "docker context: $(run_limited 10 docker context show)"
  if out="$(run_limited 20 docker info --format 'server={{.ServerVersion}} os="{{.OperatingSystem}}" arch={{.Architecture}} cpus={{.NCPU}} mem_bytes={{.MemTotal}} cgroup=v{{.CgroupVersion}} kernel={{.KernelVersion}} storage={{.Driver}}')"; then
    pass "engine is running: $out"
    info "running containers: $(run_limited 15 docker ps -q | awk 'END {print NR}')"
  else
    warn "docker engine is not reachable. This is fine if it is simply stopped"
  fi
fi
if [ "$OS" = Darwin ] && command -v colima >/dev/null 2>&1; then
  say "INFO  colima profiles:"; run_limited 15 colima list | tee -a "$LOG"
fi
if command -v docker >/dev/null 2>&1; then
  say "INFO  existing Floci containers (will not be touched):"
  run_limited 15 docker ps -a --filter name=floci --format '{{.Names}} {{.Image}} {{.Status}}' | tee -a "$LOG"
fi

say ""; say "== Result: $FAILS FAIL, $WARNS WARN =="
[ -n "$MISSING" ] && info "missing tools:$MISSING"
if [ "$FAILS" -eq 0 ]; then say "PASS  preflight"; else say "FAIL  preflight"; fi
echo "Log: $LOG"
[ "$FAILS" -eq 0 ]
