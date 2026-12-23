#!/bin/bash
# wait_ready.sh [timeout_seconds]: wait until the switch has applied its startup config.
# Ready = SSH works, swss/syncd/bgp run, orchagent finished port init, every configured
# port has an OID, and every configured interface IP reached APPL_DB. Two passes in a row.
# Exit 0 when ready, 1 on timeout (prints the last check that failed).
limit=${1:-600}
start=$SECONDS
passes=0
last="no SSH yet"

# Runs on the switch. Prints "ready" or the first thing that is missing.
read -r -d '' CHECK <<'EOF'
for c in database swss syncd bgp; do
  [ "$(docker inspect -f '{{.State.Running}}' $c 2>/dev/null)" = true ] || { echo "container $c is not running"; exit; }
done
[ "$(sonic-db-cli APPL_DB EXISTS PORT_TABLE:PortInitDone)" = 1 ] || { echo "ports are not initialized"; exit; }
ports=$(sonic-db-cli CONFIG_DB KEYS 'PORT|*' | grep -c .)
oids=$(sonic-db-cli COUNTERS_DB HLEN COUNTERS_PORT_NAME_MAP)
[ "$ports" -gt 0 ] && [ "${oids:-0}" -ge "$ports" ] || { echo "port OIDs: ${oids:-0} of $ports"; exit; }
want=$(sonic-db-cli CONFIG_DB KEYS 'INTERFACE|*|*' | grep -c .)
have=$(sonic-db-cli APPL_DB KEYS 'INTF_TABLE:Ethernet*:*' | grep -c .)
[ "$have" -ge "$want" ] || { echo "interface IPs in APPL_DB: $have of $want"; exit; }
echo ready
EOF

while [ $((SECONDS - start)) -lt "$limit" ]; do
  # ControlPath=none: never reuse a master connection from before the reboot
  out=$(timeout 30 ssh -o BatchMode=yes -o ConnectTimeout=5 -o ControlPath=none -o LogLevel=ERROR \
        sonic "$CHECK" 2>/dev/null | tail -n 1)
  if [ "$out" = ready ]; then
    passes=$((passes + 1))
    if [ "$passes" -ge 2 ]; then
      echo "ready after $((SECONDS - start)) s"
      exit 0
    fi
  else
    passes=0
    last=${out:-"no SSH yet"}
  fi
  sleep 3
done
echo "not ready after $limit s: $last" >&2
exit 1
