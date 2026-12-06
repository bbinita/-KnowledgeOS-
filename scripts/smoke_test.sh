#!/usr/bin/env bash
# End-to-end smoke test through the Vite dev proxy.
# Exercises the real HTTP surface: CSRF, session auth, upload, download, delete.
set -euo pipefail

BASE="${BASE:-http://127.0.0.1:5173/api/v1}"
JAR="$(mktemp)"
PDF="$(mktemp --suffix=.pdf)"
MD="$(mktemp --suffix=.md)"
DOWNLOAD="$(mktemp)"
EMAIL="smoke-$(date +%s)@example.com"
PASSWORD="Sm0keTest!23"

cleanup() {
  rm -f "$JAR" "$PDF" "$MD" "$DOWNLOAD"
}
trap cleanup EXIT

json_field() {
  python3 -c "import sys,json; data=json.load(sys.stdin); print(data$1)"
}

echo "== waiting for the stack =="
for _ in $(seq 1 30); do
  if curl -fsS "$BASE/health/" >/dev/null 2>&1; then break; fi
  sleep 1
done
curl -fsS "$BASE/health/" >/dev/null

echo "== csrf =="
curl -fsS -c "$JAR" -b "$JAR" "$BASE/auth/csrf/" >/dev/null
csrf() { awk '$6 == "csrftoken" { print $7 }' "$JAR"; }

echo "== register =="
curl -fsS -c "$JAR" -b "$JAR" \
  -H "X-CSRFToken: $(csrf)" -H "Content-Type: application/json" \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\",\"first_name\":\"Smoke\"}" \
  "$BASE/auth/register/" >/dev/null

echo "== create workspace =="
WORKSPACE_ID=$(curl -fsS -c "$JAR" -b "$JAR" \
  -H "X-CSRFToken: $(csrf)" -H "Content-Type: application/json" \
  -d '{"name":"Smoke Test Workspace","description":"Created by scripts/smoke_test.sh"}' \
  "$BASE/workspaces/" | json_field '["id"]')
echo "   workspace $WORKSPACE_ID"

printf '%%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%%%EOF\n' > "$PDF"
printf '# Smoke notes\n\nRetrieval augmented generation grounds answers in sources.\n' > "$MD"

echo "== upload pdf =="
DOC_PDF=$(curl -fsS -c "$JAR" -b "$JAR" \
  -H "X-CSRFToken: $(csrf)" -F "file=@$PDF" \
  "$BASE/workspaces/$WORKSPACE_ID/documents/" | json_field '["id"]')

echo "== upload markdown =="
DOC_MD=$(curl -fsS -c "$JAR" -b "$JAR" \
  -H "X-CSRFToken: $(csrf)" -F "file=@$MD" \
  "$BASE/workspaces/$WORKSPACE_ID/documents/" | json_field '["id"]')

echo "== duplicate upload is rejected =="
STATUS=$(curl -sS -o /dev/null -w '%{http_code}' -c "$JAR" -b "$JAR" \
  -H "X-CSRFToken: $(csrf)" -F "file=@$PDF" \
  "$BASE/workspaces/$WORKSPACE_ID/documents/")
[ "$STATUS" = "409" ] || { echo "expected 409, got $STATUS"; exit 1; }

echo "== list + dashboard =="
curl -fsS -b "$JAR" "$BASE/workspaces/$WORKSPACE_ID/documents/" |
  python3 -c 'import sys,json; d=json.load(sys.stdin); assert d["count"]==2, d; print("   documents:", d["count"])'
curl -fsS -b "$JAR" "$BASE/dashboard/" |
  python3 -c 'import sys,json; d=json.load(sys.stdin); assert d["document_count"]==2, d; assert d["workspace_count"]>=1; print("   dashboard docs:", d["document_count"])'

echo "== download round-trip =="
curl -fsS -b "$JAR" -o "$DOWNLOAD" "$BASE/documents/$DOC_MD/download/"
grep -q "Retrieval augmented generation" "$DOWNLOAD" || { echo "download content mismatch"; exit 1; }

echo "== delete document + workspace =="
curl -fsS -X DELETE -c "$JAR" -b "$JAR" -H "X-CSRFToken: $(csrf)" \
  "$BASE/documents/$DOC_PDF/" -o /dev/null
curl -fsS -X DELETE -c "$JAR" -b "$JAR" -H "X-CSRFToken: $(csrf)" \
  "$BASE/workspaces/$WORKSPACE_ID/" -o /dev/null

echo "== logout =="
curl -fsS -X POST -c "$JAR" -b "$JAR" -H "X-CSRFToken: $(csrf)" \
  "$BASE/auth/logout/" -o /dev/null

echo "== cleanup test account =="
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -d "$ROOT/backend" ]; then
  (cd "$ROOT/backend" && uv run python manage.py shell -c \
    "from apps.accounts.models import User; User.objects.filter(email='$EMAIL').delete()" \
    >/dev/null 2>&1) || true
fi

echo
echo "SMOKE TEST PASSED"
