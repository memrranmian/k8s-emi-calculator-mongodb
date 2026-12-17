# Beginner's Step-by-Step Guide: Building & Deploying the Loan EMI Calculator on Kubernetes

This guide is written for **complete beginners**. It explains every tool, why we need it, and the exact commands to copy and paste to build and run this entire project from scratch on a **Windows 10/11 PC** using **WSL2 (Ubuntu Linux)**.

---

## What Are We Building? (In Plain English)

1. **A Website (Loan EMI Calculator)**: You enter a loan amount, interest rate, and number of months, and it calculates your monthly payment without refreshing the page.
2. **A Database (MongoDB)**: Saves every calculation so you can see your last 10 calculations. Instead of 1 database, we run **3 copies** (a Replica Set) so if one crashes, no data is lost.
3. **Kubernetes (Minikube)**: A mini cloud on your own laptop that manages your website and databases, automatically restarts them if they crash, balances traffic between them, and adds more website copies when lots of people visit at once.

---

## Step 1: Set Up Your Environment (Windows + WSL2 Ubuntu)

### 1.1 Install WSL2 (Ubuntu Linux inside Windows)
1. Click the **Start** button, type `PowerShell`, right-click **Windows PowerShell**, and choose **Run as Administrator**.
2. Paste this command and press **Enter**:
   ```powershell
   wsl --install -d Ubuntu
   ```
3. **Restart your computer** when asked.
4. After restarting, an **Ubuntu** window will open and ask you to create a **username** and **password** (remember this password!).

### 1.2 Open Your Project Folder in Ubuntu (WSL)
Whenever this guide says **"In Ubuntu"**, open the **Ubuntu** app from your Start menu and go to your project folder:
```bash
cd "/mnt/d/sem-3-studies/Cloud Computing 26/finals/assgn/ccassgn4/ccproj4-2"
```
*(Note: In WSL, your Windows `D:\` drive is `/mnt/d/`.)*

### 1.3 Get the Project Files & Folder Layout
If you are starting on a brand-new machine, clone the repository so every file is already in the right folder:
```bash
git clone https://github.com/memrranmian/k8s-emi-calculator-mongodb.git
cd k8s-emi-calculator-mongodb
```

Make sure your project folder has this exact structure before running Milestone 01 onward:
```text
k8s-emi-calculator-mongodb/
├── app/                         # Milestone 01 & 02: Web App & Container
│   ├── public/
│   │   └── index.html           # Frontend UI (HTML + Bootstrap 5 + jQuery AJAX)
│   ├── server.js                # Backend API (/health, /api/emi, /api/history)
│   ├── package.json             # Node.js dependencies (express, mongodb)
│   ├── package-lock.json        # Locked dependency versions
│   ├── Dockerfile               # Builds the emi-web:1.0 container image
│   ├── .dockerignore            # Keeps node_modules/.env out of Docker image
│   └── .env.example             # Sample environment variables
├── k8s/                         # Milestone 02, 03 & 04: Kubernetes YAML Files
│   ├── 00-namespace.yaml        # Creates the "emi" namespace
│   ├── 01-configmap.yaml        # Stores MONGO_URL for the 3-node replica set
│   ├── 02-mongo-service.yaml    # Headless service for MongoDB pods
│   ├── 03-mongo-statefulset.yaml# 3 MongoDB pods (mongo-0,1,2) + 1Gi storage each
│   ├── 04-mongo-init-job.yaml   # One-time job to initialize MongoDB replica set rs0
│   ├── 05-emi-web-deployment.yaml# 3 emi-web pods + /health probes + CPU/RAM limits
│   ├── 06-emi-web-service.yaml  # Internal ClusterIP service for emi-web
│   ├── 07-ingress.yaml          # Routes http://emi.local to emi-web
│   └── 08-hpa.yaml              # Autoscaler (1 to 5 pods at 50% CPU)
├── scripts/                     # Automation & Verification Scripts
│   ├── verify-math.js           # Milestone 01: Checks EMI formula math
│   ├── m2_verify.sh             # Milestone 02: Checks replica set & PVC persistence
│   ├── m3_tests.sh              # Milestone 03: Checks load balancing & self-healing
│   ├── m4_loadtest.py           # Milestone 04: Runs httperf load tests & HPA test
│   └── generate_graphs.py       # Milestone 04: Creates the 3 PNG graphs
├── docker-compose.yml           # Optional: Run Milestone 01 locally with Docker
└── README.md                    # Project overview
```

---

## Step 2: Install All Required Tools (Inside Ubuntu)

Copy and paste these commands one block at a time inside **Ubuntu**.

### 2.1 Update Ubuntu & Install Basic Tools (`curl`, `httperf`, `python3`, `pip`)
```bash
sudo apt-get update
sudo apt-get install -y curl git httperf python3 python3-pip apt-transport-https ca-certificates
```

### 2.2 Install Python Libraries (for Load Testing & Graphs)
```bash
python3 -m pip install --break-system-packages matplotlib psutil
```

### 2.3 Install Docker (to Package the App into a Container)
```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
newgrp docker
```
Verify Docker works:
```bash
docker --version
```

### 2.4 Install `kubectl` (to Talk to Kubernetes)
```bash
curl -LO "https://dl.k8s.io/release/$(curl -L -s https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
sudo install -o root -g root -m 0755 kubectl /usr/local/bin/kubectl
rm kubectl
kubectl version --client
```

### 2.5 Install `minikube` (Your Local Kubernetes Cluster)
```bash
curl -LO https://storage.googleapis.com/minikube/releases/latest/minikube-linux-amd64
sudo install minikube-linux-amd64 /usr/local/bin/minikube
rm minikube-linux-amd64
minikube version
```

### 2.6 Install Node.js (Optional, for Running the Math Check Locally)
```bash
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt-get install -y nodejs
node -v
```

---

## Step 3: Start Minikube & Enable Required Addons

1. Start Minikube (allocated 2 CPUs and 4GB RAM, ideal for a 16GB RAM laptop):
   ```bash
   minikube start --cpus=2 --memory=4096
   ```
2. Enable **NGINX Ingress** (lets you open `http://emi.local` in your browser) and **Metrics Server** (lets Kubernetes measure CPU for autoscaling):
   ```bash
   minikube addons enable ingress
   minikube addons enable metrics-server
   ```
3. Confirm Minikube is running:
   ```bash
   minikube status
   ```

---

## Step 4: Milestone 01 — Verify the App & Math Formula

1. Test the EMI math formula (`P = 500000`, `rate = 12%`, `n = 24` → `EMI = 23536.74`):
   ```bash
   node scripts/verify-math.js
   ```
2. *(Optional)* To test the app locally with Docker Compose before Kubernetes:
   ```bash
   docker compose up --build
   ```
   Open `http://localhost:8080` in your browser, test it, then press `Ctrl+C` and run `docker compose down`.

---

## Step 5: Milestone 02 — Build the Container & Deploy to Kubernetes

1. Point your terminal to Minikube's internal Docker so Minikube can see the image you build:
   ```bash
   eval $(minikube docker-env)
   ```
2. Build the web app image (`emi-web:1.0`):
   ```bash
   docker build -t emi-web:1.0 ./app
   ```
3. Deploy all Kubernetes files in the `k8s/` folder:
   ```bash
   kubectl apply -f k8s/
   ```
4. Wait for the 3 MongoDB databases (`mongo-0`, `mongo-1`, `mongo-2`), the replica set setup job (`mongo-init`), and the 3 web pods (`emi-web`) to become ready:
   ```bash
   kubectl wait --for=condition=complete job/mongo-init -n emi --timeout=300s
   kubectl rollout status deployment/emi-web -n emi --timeout=180s
   ```
5. Check that everything is `Running` and `Bound`:
   ```bash
   kubectl get all,pvc,configmap -n emi -o wide
   ```
6. Open the app in your Windows browser using port-forward:
   ```bash
   kubectl port-forward --address 0.0.0.0 svc/emi-web 8080:80 -n emi
   ```
   Now open **http://localhost:8080** in Chrome or Edge, enter `500000`, `12`, `24`, and click **Calculate EMI**. Press `Ctrl+C` in Ubuntu when done.

7. Run the automated Milestone 02 verification & database persistence test (deletes `mongo-1` and proves no data is lost):
   ```bash
   bash scripts/m2_verify.sh
   ```

---

## Step 6: Milestone 03 — Ingress (`http://emi.local`), Load Balancing & Self-Healing

1. Map `emi.local` to Minikube's IP inside Ubuntu:
   ```bash
   echo "$(minikube ip) emi.local" | sudo tee -a /etc/hosts
   ```
2. Run the automated Milestone 03 tests (3-replica & 5-replica load distribution, web pod deletion, MongoDB PRIMARY deletion, and zero-downtime rolling update `1.0` → `1.1` → `1.0`):
   ```bash
   bash scripts/m3_tests.sh
   ```
3. To view **http://emi.local/** in your **Windows** browser:
   - In **Ubuntu** (keep this running):
     ```bash
     sudo KUBECONFIG=$HOME/.kube/config kubectl port-forward --address 0.0.0.0 -n ingress-nginx svc/ingress-nginx-controller 80:80
     ```
   - In **Windows PowerShell (Run as Administrator)**:
     ```powershell
     Add-Content -Path "C:\Windows\System32\drivers\etc\hosts" -Value "`r`n127.0.0.1 emi.local"
     ```
   - Open **http://emi.local/** in Chrome or Edge!

---

## Step 7: Milestone 04 — Load Testing, Profiling & Autoscaling (HPA)

1. Run the automated load tests (15 fixed-replica runs of 60s each + 10-minute HPA autoscaling test, taking ~27 minutes total):
   ```bash
   python3 -u scripts/m4_loadtest.py all
   ```
2. Generate the 3 required graphs in `results/`:
   ```bash
   python3 scripts/generate_graphs.py
   ```
3. Your raw CSVs, `httperf` logs, and 3 PNG graphs (`graph1_response_time_vs_rate.png`, `graph2_pod_cpu_100rps_3rep.png`, `graph3_hpa_autoscaling.png`) are now saved in the `results/` folder!
