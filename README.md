# Cloud-Native Loan EMI Calculator on Kubernetes (Minikube)

![Kubernetes](https://img.shields.io/badge/Kubernetes-Minikube-326CE5?logo=kubernetes&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-Replica%20Set%20(StatefulSet)-47A248?logo=mongodb&logoColor=white)
![Node.js](https://img.shields.io/badge/Node.js-20%20Alpine-339933?logo=nodedotjs&logoColor=white)
![Express](https://img.shields.io/badge/Express.js-4.x-000000?logo=express&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Non--Root%20Container-2496ED?logo=docker&logoColor=white)
![NGINX](https://img.shields.io/badge/Ingress-NGINX-009639?logo=nginx&logoColor=white)

A production-styled, cloud-native **Loan EMI (Equated Monthly Instalment) Calculator** built with **Node.js/Express**, **jQuery**, and **Bootstrap 5**, backed by a **3-member MongoDB Replica Set** (`StatefulSet` with `PersistentVolumeClaims`), exposed via **NGINX Ingress**, and automatically scaled using a **Kubernetes Horizontal Pod Autoscaler (`autoscaling/v2`)**.

---

## Architecture

```mermaid
flowchart LR
    Client["Client / httperf Load Generator"] -->|HTTP http://emi.local| Ingress["NGINX Ingress Controller"]
    Ingress --> Service["ClusterIP Service (emi-web)"]
    Service --> Pod1["emi-web Pod 1"]
    Service --> Pod2["emi-web Pod 2"]
    Service --> Pod3["emi-web Pod N"]
    HPA["HPA (1-5 Pods @ 50% CPU)"] -.->|scales| Service
    Pod1 & Pod2 & Pod3 -->|MONGO_URL replicaSet=rs0| Mongo0["mongo-0 (PRIMARY) + 1Gi PVC"]
    Mongo0 <--> Mongo1["mongo-1 (SECONDARY) + 1Gi PVC"]
    Mongo0 <--> Mongo2["mongo-2 (SECONDARY) + 1Gi PVC"]
```

---

## Skills & Cloud-Native Concepts Demonstrated

- **Containerization & Security**: Multi-layer `node:20-alpine` [Dockerfile](app/Dockerfile) running as a non-root user (`USER node`) with `.dockerignore` optimization.
- **Stateful Workloads & High Availability**: 3-node MongoDB `StatefulSet` (`rs0`) with headless `Service`, `volumeClaimTemplates` (`1Gi` PVCs), automated `Job` (`mongo-init`) replica-set initialization, and verified PRIMARY failover & PVC persistence.
- **Traffic Routing & Load Balancing**: NGINX `Ingress` (`emi.local`) distributing traffic across `ClusterIP`-backed web replicas with `/health` readiness and liveness probes.
- **Zero-Downtime Operations**: Rolling updates (`1.0` → `1.1`) and rollbacks (`kubectl rollout undo`) verified under continuous traffic with zero failed requests.
- **Autoscaling & Performance Benchmarking**: `HorizontalPodAutoscaler` (`autoscaling/v2`, 1–5 pods at 50% CPU) evaluated using `httperf` (10–200 req/s across 1, 2, and 3 replicas), `kubectl top pods`, and `psutil` host profiling, with `matplotlib` visualization scripts.
- **Twelve-Factor Configuration**: Environment-driven `MONGO_URL` via Kubernetes `ConfigMap` and dynamic pod identification via `HOSTNAME` (zero hardcoded credentials or hosts).

---

## Repository Structure

```text
├── app/
│   ├── public/index.html            # Responsive Bootstrap 5 + jQuery AJAX UI (no postback)
│   ├── server.js                    # Express API (/health, /api/emi, /api/history)
│   ├── package.json                 # Express & official MongoDB driver
│   ├── Dockerfile                   # Non-root node:20-alpine image
│   ├── .dockerignore                # Lean build context
│   └── .env.example                 # Environment variable template
├── k8s/
│   ├── 00-namespace.yaml            # Namespace: emi
│   ├── 01-configmap.yaml            # ConfigMap: MONGO_URL for rs0 replica set
│   ├── 02-mongo-service.yaml        # Headless Service: mongo (clusterIP: None)
│   ├── 03-mongo-statefulset.yaml    # StatefulSet: 3 MongoDB pods + 1Gi PVCs
│   ├── 04-mongo-init-job.yaml       # Job: initiates rs0 replica set via mongosh
│   ├── 05-emi-web-deployment.yaml   # Deployment: 3 replicas, probes, CPU/Mem limits
│   ├── 06-emi-web-service.yaml      # ClusterIP Service: emi-web
│   ├── 07-ingress.yaml              # Ingress: emi.local -> emi-web:80
│   └── 08-hpa.yaml                  # HPA (autoscaling/v2): 1-5 pods @ 50% CPU
├── scripts/
│   ├── verify-math.js               # Unit test for EMI calculation formula
│   ├── m2_verify.sh                 # Replica set, API & PVC persistence verification
│   ├── m3_tests.sh                  # Load distribution, self-healing & rolling update tests
│   ├── m4_loadtest.py               # Automated httperf load tests, profiling & HPA runner
│   └── generate_graphs.py           # Matplotlib graph generator
├── docker-compose.yml               # Local containerized dev/test setup
└── README.md
```

---

## Quick Start on Minikube

### 1. Start Minikube & Enable Addons
```bash
minikube start --cpus=2 --memory=4096
minikube addons enable ingress
minikube addons enable metrics-server
```

### 2. Build the Image Inside Minikube's Docker Daemon
```bash
eval $(minikube docker-env)
docker build -t emi-web:1.0 ./app
```

### 3. Deploy the Entire Stack
```bash
kubectl apply -f k8s/
kubectl wait --for=condition=complete job/mongo-init -n emi --timeout=300s
kubectl rollout status deployment/emi-web -n emi --timeout=180s
kubectl get all,pvc,configmap -n emi -o wide
```

### 4. Access the Application
- **Port-Forward**:
  ```bash
  kubectl port-forward svc/emi-web 8080:80 -n emi
  # Open http://localhost:8080
  ```
- **Ingress (`http://emi.local`)**:
  - Linux / WSL: add `$(minikube ip) emi.local` to `/etc/hosts`.
  - Windows (Docker driver): run `minikube tunnel` and map `127.0.0.1 emi.local` in `C:\Windows\System32\drivers\etc\hosts`.

---

## Verification & Load Testing

```bash
node scripts/verify-math.js          # Verify EMI formula (P=500000, r=12%, n=24 -> 23536.74)
bash scripts/m2_verify.sh            # Verify MongoDB replica set & PVC persistence
bash scripts/m3_tests.sh             # Verify load balancing, self-healing & rolling updates
python3 scripts/m4_loadtest.py all   # Run 15 fixed-replica benchmarks + 10-min HPA test
python3 scripts/generate_graphs.py   # Generate performance & autoscaling graphs
```
