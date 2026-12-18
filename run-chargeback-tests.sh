#!/bin/bash
set -u
DIR="$(cd "$(dirname "$0")" && pwd)"
URL="${CHARGEBACK_URL:-http://localhost:5678/webhook/chargeback}"
run_one() {
  local key="$1"; local payload="$DIR/tests/test-${key}.json"; local out="$DIR/tests/test-${key}-response.json"
  echo "=== TEST $key $(TZ=America/Los_Angeles date '+%H:%M:%S PST') ==="
  local code start end elapsed
  start=$(date +%s)
  code=$(curl -s -o "$out" -w "%{http_code}" --max-time 240 -X POST "$URL" -H "Content-Type: application/json" --data @"$payload")
  end=$(date +%s); elapsed=$((end - start))
  echo "HTTP $code in ${elapsed}s"
  if [ "$code" = "200" ]; then python3 - "$out" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
print("ranking:", d.get("ranking"), "counts:", d.get("counts"), "totals:", d.get("totals"), "urgent:", d.get("urgent_list"), "review:", d.get("review_list"))
for t in d.get("disputes", []):
    print(" ", t["dispute_id"], t["reason"], t.get("amount"), "+", t.get("fee"), "=", t.get("exposure"), t.get("verdict"), t.get("completeness_pct"), "%", t.get("urgency"), "due", t.get("due_in_days"), "missing", t.get("missing_evidence"), "rank", t.get("rank"), "| draft:", (t.get("rebuttal_draft") or "-")[:300])
PYEOF
  else echo "FAILED - see $out"; head -c 500 "$out"; echo; fi
}
if [ $# -gt 0 ]; then for k in "$@"; do run_one "$k"; done; else
run_one T3; run_one T4; run_one T2; sleep 75; run_one T1; sleep 75; run_one T5
fi
