#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RES_DIR="$REPO_DIR/results"
mkdir -p "$RES_DIR"
MINIKUBE_IP=$(minikube ip)
CURL_OPTS=(--resolve "emi.local:80:$MINIKUBE_IP")

echo "=== Milestone 02 Verification ==="

echo "[1/4] Capturing kubectl get all,pvc,configmap -n emi -o wide..."
kubectl get all,pvc,configmap -n emi -o wide | tee "$RES_DIR/m2_resources.txt"

echo "[2/4] Capturing mongo-init job logs and rs.status()..."
{
  echo "--- kubectl logs job/mongo-init -n emi ---"
  kubectl logs job/mongo-init -n emi
  echo ""
  echo "--- rs.status() (trimmed to member names and states) ---"
  kubectl exec -n emi mongo-0 -- mongosh --quiet --eval 'printjson(rs.status().members.map(m => ({ _id: m._id, name: m.name, stateStr: m.stateStr, health: m.health })))'
} | tee "$RES_DIR/m2_mongo_init.txt"

echo "[3/4] Verifying API endpoints (Health, Assignment Test Case P=500000 rate=12 n=24, History)..."
{
  echo "--- GET /health ---"
  curl -s "${CURL_OPTS[@]}" -w "\nHTTP %{http_code}\n" http://emi.local/health
  echo "--- POST /api/emi (P=500000, rate=12, n=24) ---"
  curl -s "${CURL_OPTS[@]}" -X POST http://emi.local/api/emi \
    -H "Content-Type: application/json" \
    -d '{"principal":500000,"rate":12,"months":24}'
  echo ""
  echo "--- POST /api/emi (P=250000, rate=8.5, n=36) ---"
  curl -s "${CURL_OPTS[@]}" -X POST http://emi.local/api/emi \
    -H "Content-Type: application/json" \
    -d '{"principal":250000,"rate":8.5,"months":36}'
  echo ""
  echo "--- GET /api/history ---"
  curl -s "${CURL_OPTS[@]}" http://emi.local/api/history
  echo ""
} | tee "$RES_DIR/m2_api_verify.txt"

echo "[4/4] Running Persistence Test (delete pod mongo-1)..."
{
  echo "--- BEFORE deleting mongo-1 ---"
  kubectl get pod mongo-1 -n emi -o wide
  kubectl get pvc mongo-data-mongo-1 -n emi
  echo "Documents in emidb.calculations before delete:"
  kubectl exec -n emi mongo-0 -- mongosh --quiet --eval 'db.getSiblingDB("emidb").calculations.countDocuments({})'
  
  echo ""
  echo "--- Deleting pod/mongo-1 ---"
  kubectl delete pod mongo-1 -n emi
  echo "Waiting for mongo-1 to become Ready..."
  kubectl wait --for=condition=ready pod/mongo-1 -n emi --timeout=120s
  
  echo ""
  echo "--- AFTER mongo-1 recreated ---"
  kubectl get pod mongo-1 -n emi -o wide
  kubectl get pvc mongo-data-mongo-1 -n emi
  echo "Documents in emidb.calculations after recreate:"
  kubectl exec -n emi mongo-0 -- mongosh --quiet --eval 'db.getSiblingDB("emidb").calculations.countDocuments({})'
} | tee "$RES_DIR/m2_persistence_test.txt"

echo "✅ Milestone 02 verification complete. Results saved in $RES_DIR/"
