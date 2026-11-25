#!/usr/bin/env python3
import csv
import os
from collections import defaultdict
import matplotlib.pyplot as plt

REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RES_DIR = os.path.join(REPO_DIR, "results")


def plot_graph1():
    data = defaultdict(lambda: {"rates": [], "resp": []})
    summary_path = os.path.join(RES_DIR, "m4_fixed_summary.csv")
    with open(summary_path, "r") as f:
        for row in csv.DictReader(f):
            rep = int(row["replicas"])
            data[rep]["rates"].append(int(row["rate"]))
            data[rep]["resp"].append(float(row["avg_response_ms"]))

    plt.figure(figsize=(8, 5))
    for rep in sorted(data.keys()):
        plt.plot(data[rep]["rates"], data[rep]["resp"], marker="o", linewidth=2, label=f"{rep} Replica(s)")

    plt.title("Graph 1: Average Response Time vs Request Rate")
    plt.xlabel("Request Rate (req/s)")
    plt.ylabel("Average Response Time (ms)")
    plt.xticks([10, 25, 50, 100, 200])
    plt.grid(True, linestyle="--", alpha=0.6)
    plt.legend()
    plt.tight_layout()
    out = os.path.join(RES_DIR, "graph1_response_time_vs_rate.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"Saved {out}")


def plot_graph2():
    # Per-pod CPU utilization (%) over time for 100 req/s with 3 replicas
    # cpu_requests = 100m -> utilization % = (cpu_millicores / 100) * 100 = cpu_millicores %
    pods_path = os.path.join(RES_DIR, "m4_pods_r3_rate100.csv")
    pod_series = defaultdict(lambda: {"t": [], "cpu_pct": []})
    timestamps = []
    with open(pods_path, "r") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        print("No data in m4_pods_r3_rate100.csv")
        return

    # Group by timestamp index
    unique_ts = []
    for r in rows:
        if r["timestamp"] not in unique_ts:
            unique_ts.append(r["timestamp"])
    ts_to_sec = {ts: i * 15 for i, ts in enumerate(unique_ts)}

    for r in rows:
        if r["pod"].startswith("emi-web"):
            pod_series[r["pod"]]["t"].append(ts_to_sec[r["timestamp"]])
            pod_series[r["pod"]]["cpu_pct"].append(float(r["cpu_millicores"]))  # 100m request => m == %

    plt.figure(figsize=(8, 5))
    for pod, s in sorted(pod_series.items()):
        plt.plot(s["t"], s["cpu_pct"], marker="s", linewidth=2, label=pod)

    plt.title("Graph 2: Per-Pod CPU Utilization (%) at 100 req/s (3 Replicas)")
    plt.xlabel("Elapsed Time (seconds)")
    plt.ylabel("CPU Utilization (% of 100m request)")
    plt.grid(True, linestyle="--", alpha=0.6)
    plt.legend(fontsize=8)
    plt.tight_layout()
    out = os.path.join(RES_DIR, "graph2_pod_cpu_100rps_3rep.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"Saved {out}")


def plot_graph3():
    hpa_path = os.path.join(RES_DIR, "m4_hpa_timeline.csv")
    t, rate, cpu, reps = [], [], [], []
    with open(hpa_path, "r") as f:
        for row in csv.DictReader(f):
            t.append(int(row["elapsed_s"]) / 60.0)
            rate.append(int(row["req_rate"]))
            cpu.append(int(row["cpu_pct"]))
            reps.append(int(row["current_replicas"]))

    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(9, 8), sharex=True)

    ax1.step(t, rate, where="post", color="#1f77b4", linewidth=2)
    ax1.set_ylabel("Request Rate\n(req/s)")
    ax1.set_title("Graph 3: HPA Autoscaling Test (10-Minute Timeline)")
    ax1.grid(True, linestyle="--", alpha=0.6)

    ax2.plot(t, cpu, color="#d62728", marker=".", linewidth=2)
    ax2.axhline(50, color="gray", linestyle="--", label="Target 50%")
    ax2.set_ylabel("Avg CPU\nUtilization (%)")
    ax2.legend(loc="upper right")
    ax2.grid(True, linestyle="--", alpha=0.6)

    ax3.step(t, reps, where="post", color="#2ca02c", marker="o", linewidth=2)
    ax3.set_ylabel("Web Replicas")
    ax3.set_xlabel("Time (minutes)")
    ax3.set_yticks([1, 2, 3, 4, 5])
    ax3.grid(True, linestyle="--", alpha=0.6)

    plt.tight_layout()
    out = os.path.join(RES_DIR, "graph3_hpa_autoscaling.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"Saved {out}")


if __name__ == "__main__":
    plot_graph1()
    plot_graph2()
    plot_graph3()
