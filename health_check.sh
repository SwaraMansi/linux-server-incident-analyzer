#!/usr/bin/env bash
# Lightweight Linux checks; safe read-only diagnostics.
set -u
echo "===== HOST ====="
hostname
date -Is
echo
echo "===== UPTIME / LOAD ====="
uptime
echo
echo "===== MEMORY ====="
free -h
echo
echo "===== DISK ====="
df -h /
echo
echo "===== TOP PROCESSES (CPU) ====="
ps -eo pid,comm,%cpu,%mem --sort=-%cpu | head -n 6
echo
echo "===== FAILED SYSTEMD SERVICES ====="
if command -v systemctl >/dev/null 2>&1; then
  systemctl --failed --no-legend || true
else
  echo "systemctl not available"
fi
echo
echo "===== RECENT ERROR-LEVEL JOURNAL ENTRIES ====="
if command -v journalctl >/dev/null 2>&1; then
  journalctl -p err -n 20 --no-pager 2>/dev/null || echo "Journal not readable or unavailable"
else
  echo "journalctl not available"
fi
