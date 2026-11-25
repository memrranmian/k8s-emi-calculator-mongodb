#!/usr/bin/env python3
import csv
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
import psutil

REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RES_DIR = os.path.join(REPO_DIR, "results")
K8S_DIR = os.path.join(REPO_DIR, "k8s")
os.makedirs(RES_DIR, exist_ok=True)


def run_cmd(cmd):
    return subprocess.run(cmd, shell=True, text=True, capture_output=True)


def get_minikube_ip():
    res = run_cmd("minikube ip")
    return res.stdout.strip()


def generate_sesslog(filepath, count):
    with open(filepath, "w") as f:
        for i in range(count):
            p = random.randint(50000, 1000000)
            r = round(random.uniform(5.0, 18.0), 2)
            m = random.randint(12, 120)
            body = f'{{"principal":{p},"rate":{r},"months":{m}}}'
            f.write(f"/api/emi method=POST contents='{body}'\n")
            if i < count - 1:
                f.write("\n")


def parse_httperf(output):
    resp_ms = 0.0
    errors = 0
    replies = 0
    m_resp = re.search(r"Reply time \[ms\]:\s*response\s+([\d.]+)", output)
    if m_resp:
        resp_ms = float(m_resp.group(1))
    m_err = re.search(r"Errors:\s*total\s+(\d+)", output)
    if m_err:
        errors = int(m_err.group(1))
    m_status = re.search(r"Reply status:.*?4xx=(\d+)\s+5xx=(\d+)", output)
    if m_status:
        errors += int(m_status.group(1)) + int(m_status.group(2))
    m_rep = re.search(r"Total:\s*connections\s+\d+\s+requests\s+\d+\s+replies\s+(\d+)", output)
    if m_rep:
        replies = int(m_rep.group(1))
    return resp_ms, errors, replies


def parse_cpu_millicores(cpu_str):
    cpu_str = cpu_str.strip()
    if cpu_str.endswith("m"):
        return int(cpu_str[:-1])
    return int(float(cpu_str) * 1000)


def parse_mem_mib(mem_str):
    mem_str = mem_str.strip()
    if mem_str.endswith("Mi"):
        return int(mem_str[:-2])
    if mem_str.endswith("Gi"):
        return int(float(mem_str[:-2]) * 1024)
    if mem_str.endswith("Ki"):
        return int(float(mem_str[:-2]) / 1024)
    return 0


def profile_run(stop_event, pods_csv, host_csv):
    def poll_pods():
        with open(pods_csv, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "pod", "cpu_millicores", "memory_mib"])
            while not stop_event.is_set():
                ts = datetime.now().isoformat(timespec="seconds")
                res = run_cmd("kubectl top pods -n emi --no-headers")
                if res.returncode == 0:
                    for line in res.stdout.strip().splitlines():
                        parts = line.split()
                        if len(parts) >= 3:
                            writer.writerow([ts, parts[0], parse_cpu_millicores(parts[1]), parse_mem_mib(parts[2])])
                f.flush()
                stop_event.wait(15)

    def poll_host():
        psutil.cpu_percent(interval=None)
        with open(host_csv, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "host_cpu_percent"])
            while not stop_event.is_set():
                cpu = psutil.cpu_percent(interval=1)
                ts = datetime.now().isoformat(timespec="seconds")
                writer.writerow([ts, cpu])
                f.flush()

    t1 = threading.Thread(target=poll_pods, daemon=True)
    t2 = threading.Thread(target=poll_host, daemon=True)
    t1.start()
    t2.start()
    return t1, t2


def run_httperf(server_ip, rate, duration_s, sessfile, raw_out_file):
    num_sessions = rate * duration_s
    res = subprocess.run(
        [
            "httperf",
            "--server=emi.local",
            "--port=80",
            "--add-header=Content-Type: application/json\n",
            f"--wsesslog={num_sessions},0,{sessfile}",
            f"--rate={rate}",
            "--timeout=5",
        ],
        text=True,
        capture_output=True,
    )
    with open(raw_out_file, "w") as f:
        f.write(res.stdout + "\n" + res.stderr)
    return parse_httperf(res.stdout)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    server_ip = get_minikube_ip()
    print(f"Target Ingress IP: {server_ip} (Host: emi.local)")

    # Create reusable session log with 500 random valid POST /api/emi requests (httperf max is 1000; wraps around)
    sessfile = os.path.join(tempfile.gettempdir(), "emi_sesslog.txt")
    print("Generating random valid workload session file (500 templates)...")
    generate_sesslog(sessfile, 500)

    if mode in ("all", "fixed"):
        # Ensure HPA is not interfering during fixed replica runs
        run_cmd("kubectl delete hpa emi-web -n emi --ignore-not-found")
        summary_csv = os.path.join(RES_DIR, "m4_fixed_summary.csv")
        with open(summary_csv, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["replicas", "rate", "avg_response_ms", "errors", "total_replies"])

            for replicas in [1, 2, 3]:
                print(f"\n=== Scaling emi-web to {replicas} replica(s) ===")
                run_cmd(f"kubectl scale deployment emi-web --replicas={replicas} -n emi")
                run_cmd("kubectl rollout status deployment/emi-web -n emi --timeout=120s")
                time.sleep(5)

                for rate in [10, 25, 50, 100, 200]:
                    print(f"  -> Running {rate} req/s for 60s (replicas={replicas})...")
                    stop_ev = threading.Event()
                    pods_csv = os.path.join(RES_DIR, f"m4_pods_r{replicas}_rate{rate}.csv")
                    host_csv = os.path.join(RES_DIR, f"m4_host_r{replicas}_rate{rate}.csv")
                    raw_out = os.path.join(RES_DIR, f"m4_httperf_r{replicas}_rate{rate}.txt")

                    t1, t2 = profile_run(stop_ev, pods_csv, host_csv)
                    avg_ms, errs, reps = run_httperf(server_ip, rate, 60, sessfile, raw_out)
                    stop_ev.set()
                    t1.join(timeout=5)
                    t2.join(timeout=5)

                    print(f"     Result: avg_response={avg_ms} ms, errors={errs}, replies={reps}")
                    writer.writerow([replicas, rate, avg_ms, errs, reps])
                    f.flush()
                    time.sleep(5)

    if mode in ("all", "hpa"):
        print("\n=== Starting Milestone 04 Autoscaling (HPA) 10-minute Test ===")
        run_cmd("kubectl delete hpa emi-web -n emi --ignore-not-found")
        run_cmd("kubectl scale deployment emi-web --replicas=1 -n emi")
        run_cmd("kubectl rollout status deployment/emi-web -n emi --timeout=120s")
        print("Waiting 65s for metrics-server CPU window to cool down to idle...")
        time.sleep(65)
        run_cmd(f'kubectl apply -f "{os.path.join(K8S_DIR, "08-hpa.yaml")}"')
        time.sleep(15)

        hpa_csv = os.path.join(RES_DIR, "m4_hpa_timeline.csv")
        current_rate = {"val": 10}
        stop_hpa = threading.Event()
        start_time = time.time()

        def poll_hpa():
            with open(hpa_csv, "w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["timestamp", "elapsed_s", "req_rate", "cpu_pct", "current_replicas", "desired_replicas"])
                while not stop_hpa.is_set():
                    ts = datetime.now().isoformat(timespec="seconds")
                    elapsed = int(time.time() - start_time)
                    res = run_cmd("kubectl get hpa emi-web -n emi -o jsonpath='{.status.currentMetrics[0].resource.current.averageUtilization},{.status.currentReplicas},{.status.desiredReplicas}'")
                    parts = res.stdout.strip().strip("'").split(",")
                    cpu_pct = parts[0] if len(parts) > 0 and parts[0].isdigit() else "0"
                    curr_rep = parts[1] if len(parts) > 1 and parts[1].isdigit() else "1"
                    des_rep = parts[2] if len(parts) > 2 and parts[2].isdigit() else "1"
                    writer.writerow([ts, elapsed, current_rate["val"], cpu_pct, curr_rep, des_rep])
                    f.flush()
                    print(f"  [t={elapsed:3d}s] rate={current_rate['val']} req/s | CPU={cpu_pct}% | replicas={curr_rep} (desired={des_rep})")
                    stop_hpa.wait(15)

        t_hpa = threading.Thread(target=poll_hpa, daemon=True)
        t_hpa.start()

        # Phase 1: 2 minutes at 10 req/s
        print("Phase 1: 120s at 10 req/s")
        current_rate["val"] = 10
        run_httperf(server_ip, 10, 120, sessfile, os.path.join(RES_DIR, "m4_hpa_phase1.txt"))

        # Phase 2: 5 minutes at 100 req/s
        print("Phase 2: 300s at 100 req/s")
        current_rate["val"] = 100
        run_httperf(server_ip, 100, 300, sessfile, os.path.join(RES_DIR, "m4_hpa_phase2.txt"))

        # Phase 3: 3 minutes at 10 req/s
        print("Phase 3: 180s at 10 req/s")
        current_rate["val"] = 10
        run_httperf(server_ip, 10, 180, sessfile, os.path.join(RES_DIR, "m4_hpa_phase3.txt"))

        stop_hpa.set()
        t_hpa.join(timeout=5)
        print("✅ HPA 10-minute test complete!")


if __name__ == "__main__":
    main()
