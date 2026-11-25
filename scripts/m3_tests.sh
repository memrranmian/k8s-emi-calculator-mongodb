#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RES_DIR="$REPO_DIR/results"
mkdir -p "$RES_DIR"
MINIKUBE_IP=$(minikube ip)
CURL_OPTS=(--resolve "emi.local:80:$MINIKUBE_IP")

echo "=== Milestone 03: Ingress, Load Balancing, Self-Healing & Rolling Update ==="

send_30_requests() {
  local outfile="$1"
  local label="$2"
  echo "--- $label (30 requests to http://emi.local/api/emi) ---" > "$outfile"
  local tmp_pods
  tmp_pods=$(mktemp)
  for i in $(seq 1 30); do
    resp=$(curl -s "${CURL_OPTS[@]}" -X POST http://emi.local/api/emi \
      -H "Content-Type: application/json" \
      -d "{\"principal\":$((100000 + i*1000)),\"rate\":10,\"months\":12}")
    pod=$(echo "$resp" | python3 -c "import sys,json; print(json.load(sys.stdin)['servedBy']['podName'])")
    echo "Req $i -> $pod" >> "$outfile"
    echo "$pod" >> "$tmp_pods"
  done
  echo "" >> "$outfile"
  echo "Summary counts:" >> "$outfile"
  sort "$tmp_pods" | uniq -c | sort -rn >> "$outfile"
  rm -f "$tmp_pods"
  cat "$outfile"
}

echo "[1/4] Load distribution with 3 replicas..."
kubectl scale deployment emi-web --replicas=3 -n emi
kubectl rollout status deployment/emi-web -n emi --timeout=120s
send_30_requests "$RES_DIR/m3_load_dist_3.txt" "3 Replicas"

echo "[2/4] Scaling by hand to 5 replicas..."
kubectl scale deployment emi-web --replicas=5 -n emi
kubectl rollout status deployment/emi-web -n emi --timeout=120s
kubectl get pods -n emi -l app=emi-web -o wide | tee -a "$RES_DIR/m3_load_dist_5.txt"
send_30_requests "$RES_DIR/m3_load_dist_5.txt" "5 Replicas"

echo "Scaling back to 3 replicas..."
kubectl scale deployment emi-web --replicas=3 -n emi
kubectl rollout status deployment/emi-web -n emi --timeout=120s

echo "[3/4] Self-healing tests..."
{
  echo "=== Self-Healing Test A: Delete one emi-web pod ==="
  WEB_POD=$(kubectl get pods -n emi -l app=emi-web -o jsonpath='{.items[0].metadata.name}')
  echo "Target web pod to delete: $WEB_POD"
  kubectl get pods -n emi -l app=emi-web
  kubectl delete pod "$WEB_POD" -n emi --wait=false
  for i in $(seq 1 8); do
    code=$(curl -s "${CURL_OPTS[@]}" -o /dev/null -w "%{http_code}" -X POST http://emi.local/api/emi -H "Content-Type: application/json" -d '{"principal":50000,"rate":10,"months":12}')
    echo "[t=${i}s] HTTP $code | Pods:"
    kubectl get pods -n emi -l app=emi-web --no-headers
    sleep 2
  done
  kubectl rollout status deployment/emi-web -n emi --timeout=120s
} | tee "$RES_DIR/m3_self_healing_web.txt"

{
  echo "=== Self-Healing Test B: Delete MongoDB PRIMARY pod ==="
  PRIMARY_POD=$(kubectl exec -n emi mongo-0 -- mongosh --quiet --eval 'print(rs.status().members.find(m => m.stateStr === "PRIMARY").name.split(".")[0])')
  echo "Current PRIMARY pod: $PRIMARY_POD"
  kubectl get pods -n emi -l app=mongo
  kubectl delete pod "$PRIMARY_POD" -n emi --wait=false
  for i in $(seq 1 12); do
    echo "[t=$((i*2))s] Mongo pods:"
    kubectl get pods -n emi -l app=mongo --no-headers
    sleep 2
  done
  kubectl wait --for=condition=ready pod/"$PRIMARY_POD" -n emi --timeout=120s
  echo "New PRIMARY elected:"
  kubectl exec -n emi mongo-0 -- mongosh --quiet --eval 'printjson(rs.status().members.map(m => ({ name: m.name, stateStr: m.stateStr })))'
  echo "Testing write via POST /api/emi after PRIMARY failover:"
  curl -s "${CURL_OPTS[@]}" -w "\nHTTP %{http_code}\n" -X POST http://emi.local/api/emi -H "Content-Type: application/json" -d '{"principal":123456,"rate":9.5,"months":18}'
} | tee "$RES_DIR/m3_self_healing_mongo.txt"

echo "[4/4] Rolling update (1.0 -> 1.1) and rollback (1.1 -> 1.0)..."
# Build emi-web:1.1 with updated footer/title
APP_DIR="$REPO_DIR/app"
cp "$APP_DIR/public/index.html" "$APP_DIR/public/index.html.bak"
sed -i 's/Cloud Computing 2026 &bull; MongoDB &bull; Kubernetes Deployment/Cloud Computing 2026 \&bull; Version 1.1 (Rolling Update) \&bull; Kubernetes/' "$APP_DIR/public/index.html"

eval $(minikube docker-env)
docker build -t emi-web:1.1 "$APP_DIR"

# Restore index.html for repo cleanliness after building 1.1
mv "$APP_DIR/public/index.html.bak" "$APP_DIR/public/index.html"

LOOP_LOG=$(mktemp)
(
  while true; do
    code=$(curl -s "${CURL_OPTS[@]}" -o /dev/null -w "%{http_code}" -X POST http://emi.local/api/emi -H "Content-Type: application/json" -d '{"principal":500000,"rate":12,"months":24}')
    echo "$(date +%H:%M:%S) HTTP $code" >> "$LOOP_LOG"
    sleep 0.2
  done
) &
LOOP_PID=$!

{
  echo "--- Updating image to emi-web:1.1 ---"
  kubectl set image deployment/emi-web emi-web=emi-web:1.1 -n emi
  kubectl rollout status deployment/emi-web -n emi --timeout=120s
  echo ""
  echo "--- Rollout History ---"
  kubectl rollout history deployment/emi-web -n emi
  echo ""
  echo "--- Rolling back to 1.0 ---"
  kubectl rollout undo deployment/emi-web -n emi
  kubectl rollout status deployment/emi-web -n emi --timeout=120s
  echo ""
  echo "--- Rollout History After Undo ---"
  kubectl rollout history deployment/emi-web -n emi
} | tee "$RES_DIR/m3_rolling_update.txt"

kill "$LOOP_PID" 2>/dev/null || true
wait "$LOOP_PID" 2>/dev/null || true

{
  echo ""
  echo "--- Request Loop Summary during Rolling Update & Rollback ---"
  total_reqs=$(wc -l < "$LOOP_LOG")
  failed_reqs=$(grep -cv "HTTP 200" "$LOOP_LOG" || true)
  echo "Total requests sent: $total_reqs"
  echo "Failed requests (non-200): $failed_reqs"
  echo "Sample log lines:"
  head -n 10 "$LOOP_LOG"
} | tee -a "$RES_DIR/m3_rolling_update.txt"
rm -f "$LOOP_LOG"

echo "✅ Milestone 03 tests complete. Results saved in $RES_DIR/"
