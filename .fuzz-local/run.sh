#!/usr/bin/env bash
# Local replica of .github/workflows/api-fuzz.yml job schemathesis (not committed).
# usage: run.sh SEED [EXAMPLES] [EXTRA_ROLES...]   run from the repo root
set -uo pipefail
SEED=$1; EXAMPLES=${2:-40}; shift; shift || true; EXTRA=("$@")
ROOT=$(pwd); PORT=$((18000 + SEED % 2000))
FUZZ=$(mktemp -d "${TMPDIR:-/tmp}/fuzz-$SEED-XXXX"); GATEWAY=http://127.0.0.1:$PORT
export PYTHONPATH=$ROOT/core/tests SCHEMATHESIS_HOOKS=api_fuzz_hooks
# A private venv per run: another job in this synced directory (make -C core test) re-syncs core/.venv
# without the fuzz group and removes schemathesis mid-run.
export UV_PROJECT_ENVIRONMENT=$FUZZ/venv
(cd core && uv sync --locked --python 3.12 --group fuzz -q) || exit 3
V=$FUZZ/venv/bin
mkdir -p "$FUZZ/data" "$FUZZ/files"
declare -A TOK
{ echo "tokens:"
  for r in owner agent "${EXTRA[@]}"; do
    t=$(openssl rand -hex 32); TOK[$r]=$t
    h=$(printf %s "$t" | sha256sum | cut -d' ' -f1)
    case $r in owner) echo "  \"sha256:$h\": {id: owner, kind: person, role: owner}";;
                agent) echo "  \"sha256:$h\": {id: fuzz-agent, kind: agent, role: agent}";;
                *) echo "  \"sha256:$h\": {id: fuzz-$r, kind: person, role: $r}";; esac
  done; } > "$FUZZ/tokens.yaml"
export OWNER_TOKEN=${TOK[owner]} AGENT_TOKEN=${TOK[agent]}
cp -r apps "$FUZZ/apps"
python3 -I - "$FUZZ/apps" <<'PY'
import datetime, json, pathlib, sys
now = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
for p in pathlib.Path(sys.argv[1]).glob("*/scan.json"):
    doc = json.loads(p.read_text()); doc["scanned_at"] = now; p.write_text(json.dumps(doc))
PY
cd core
ONEMIND_TOKENS_FILE=$FUZZ/tokens.yaml ONEMIND_APPS_DIR=$FUZZ/apps ONEMIND_DATA_DIR=$FUZZ/data ONEMIND_FILES_ROOT=$FUZZ/files ONEMIND_KIOSK_FLAG=$FUZZ/kiosk/enabled \
ONEMIND_EXECUTOR=noop ONEMIND_NATS_URL="" ONEMIND_NODE_ID=fuzz-hub ONEMIND_HOST=127.0.0.1 ONEMIND_PORT=$PORT \
ONEMIND_LIMITS_READ_BURST=100000 ONEMIND_LIMITS_REQUEST_BURST=100000 ONEMIND_LIMITS_AUTH_FAILURES_PER_MIN=100000 ONEMIND_LIMITS_MAX_PENDING=100000 \
  nohup $V/python -m onemind_core > "$FUZZ/gateway.log" 2>&1 &
GW=$!; trap 'kill $GW 2>/dev/null; wait $GW 2>/dev/null' EXIT
for _ in $(seq 1 90); do curl -fsS "$GATEWAY/healthz" >/dev/null 2>&1 && break; sleep 1; done
curl -fsS "$GATEWAY/healthz" >/dev/null || { cat "$FUZZ/gateway.log"; exit 4; }
FAILED=()
step() { local name=$1; shift; echo "=== STEP $name"; if "$@"; then echo "=== OK $name"; else echo "=== FAIL $name"; FAILED+=("$name"); fi; }
st() { $V/schemathesis --config-file "$FUZZ/schemathesis.toml" run "$GATEWAY/openapi.json" -H "Authorization: Bearer $1" \
        --checks all --exclude-path /mcp --max-examples "$EXAMPLES" --seed "$SEED" --workers 1 --generation-database none --report junit --report-dir "$FUZZ/report-$2"; }
step prepare $V/python tests/api_fuzz_check.py --phase prepare --config "$FUZZ/schemathesis.toml" --gateway "$GATEWAY" || exit 5
step fuzz-agent st "$AGENT_TOKEN" agent
step check-agent $V/python tests/api_fuzz_check.py --phase agent --audit "$FUZZ/data/audit.jsonl" --log "$FUZZ/gateway.log" --gateway "$GATEWAY"
step fuzz-owner st "$OWNER_TOKEN" owner
mcp() { for t in "$AGENT_TOKEN" "$OWNER_TOKEN"; do $V/schemathesis --config-file "$FUZZ/schemathesis.toml" run "$GATEWAY/openapi.json" -H "Authorization: Bearer $t" \
          --include-path /mcp --checks not_a_server_error --max-examples "$EXAMPLES" --seed "$SEED" --workers 1 --generation-database none || return 1; done; }
step fuzz-mcp mcp
step check-owner $V/python tests/api_fuzz_check.py --phase owner --audit "$FUZZ/data/audit.jsonl" --log "$FUZZ/gateway.log" --gateway "$GATEWAY"
for r in "${EXTRA[@]}"; do step "fuzz-$r" st "${TOK[$r]}" "$r"; done
if [ ${#EXTRA[@]} -gt 0 ]; then step check-final $V/python tests/api_fuzz_check.py --phase owner --audit "$FUZZ/data/audit.jsonl" --log "$FUZZ/gateway.log" --gateway "$GATEWAY"; fi
grep -n -A30 "Traceback (most recent" "$FUZZ/gateway.log" | head -120
echo "=== RESULT seed=$SEED examples=$EXAMPLES failed=[${FAILED[*]}]"
rm -rf "$FUZZ"
[ ${#FAILED[@]} -eq 0 ]
