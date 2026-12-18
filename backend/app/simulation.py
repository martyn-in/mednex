"""Waiting-time discrete-event simulation: Traditional FCFS vs MedNex clinician-confirmed priority queue."""

from __future__ import annotations

import heapq
from pathlib import Path
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.models import Department


def run_waiting_time_simulation(
    db: Session,
    num_patients: int = 120,
    arrival_rate_per_hour: float = 24.0,
    seed: int = 42,
    use_official_arrival_log: bool = False,
    doctors_multiplier: float = 1.0,
) -> Dict[str, Any]:
    """
    Simulate an overloaded government hospital OPD session comparing:
      1. Traditional First-Come-First-Served (FCFS) per department
      2. MedNex Clinician-Confirmed Priority Scheduling (preserving arrival order within equal priority)
    Clearly tagged as synthetic simulation results, never actual hospital clinical outcomes.
    """
    departments = db.query(Department).filter(Department.is_active == True).all()
    if not departments:
        raise ValueError("No active departments configured for simulation.")

    dept_map = {
        d.name: {
            "servers": max(1, int(round(d.active_doctors * doctors_multiplier))),
            "mean_consult_min": float(d.avg_consult_minutes),
        }
        for d in departments
    }
    dept_names = list(dept_map.keys())

    official_log_path = settings.DATA_DIR / "official_arrival_log.csv"
    h1_log_path = settings.DATA_DIR / "h1_pack" / "H1_OPD_Triage_Assistant" / "data" / "arrival_log.csv"
    h1_labels_path = settings.DATA_DIR / "h1_pack" / "H1_OPD_Triage_Assistant" / "data" / "train_labels.csv"
    arrival_source = "synthetic_poisson_arrivals"

    arrivals: List[Dict[str, Any]] = []
    if use_official_arrival_log and h1_log_path.exists() and h1_labels_path.exists():
        log_df = pd.read_csv(h1_log_path)
        lbl_df = pd.read_csv(h1_labels_path)
        merged = log_df.merge(lbl_df[["visit_id", "triage_level", "department"]], on="visit_id", how="inner")
        # Use single busiest OPD day or first num_patients arrivals on 2026-08-03 (08:00 start)
        first_day = str(merged["opd_date"].iloc[0]) if len(merged) else ""
        day_df = merged[merged["opd_date"] == first_day]
        sample_df = day_df.head(num_patients) if len(day_df) >= 20 else merged.head(num_patients)
        arrival_source = f"official_h1_arrival_log ({first_day}, 2-doctor desk simulation)"
        day_start = pd.Timestamp(f"{first_day}T08:00:00")
        for idx, row in sample_df.reset_index(drop=True).iterrows():
            dept = str(row.get("department", "General Medicine"))
            if dept not in dept_map:
                dept = dept_names[0]
            prio = int(row.get("triage_level", 4))
            arr_min = max(0.0, (pd.Timestamp(row["arrival_ts"]) - day_start).total_seconds() / 60.0)
            svc_min = float(row.get("consult_minutes", 5.0))
            arrivals.append({
                "seq": idx,
                "arrival_min": arr_min,
                "department": dept,
                "priority": int(np.clip(prio, 1, 5)),
                "service_min": max(0.5, svc_min),
            })
    elif use_official_arrival_log and official_log_path.exists():
        log_df = pd.read_csv(official_log_path)
        arrival_source = "official_arrival_log"
        for idx, row in log_df.head(num_patients).iterrows():
            dept = str(row.get("department", "General Medicine"))
            if dept not in dept_map:
                dept = dept_names[0]
            prio = int(row.get("confirmed_priority", row.get("triage_level", 4)))
            arr_min = float(row.get("arrival_minute", idx * (60.0 / arrival_rate_per_hour)))
            svc_min = float(row.get("service_minutes", dept_map[dept]["mean_consult_min"]))
            arrivals.append({
                "seq": idx,
                "arrival_min": arr_min,
                "department": dept,
                "priority": int(np.clip(prio, 1, 5)),
                "service_min": max(3.0, svc_min),
            })
    else:
        rng = np.random.default_rng(seed)
        # Overloaded government hospital weights across departments & priorities
        dept_weights = np.array([1.0 if d != "General Medicine" else 2.2 for d in dept_names], dtype=np.float64)
        dept_weights /= dept_weights.sum()
        prio_choices = [1, 2, 3, 4, 5]
        prio_weights = [0.06, 0.14, 0.30, 0.30, 0.20]

        current_min = 0.0
        mean_interarrival = 60.0 / arrival_rate_per_hour
        for idx in range(num_patients):
            current_min += float(rng.exponential(mean_interarrival))
            dept = str(rng.choice(dept_names, p=dept_weights))
            prio = int(rng.choice(prio_choices, p=prio_weights))
            base_svc = dept_map[dept]["mean_consult_min"]
            # Higher acuity cases often require slightly longer stabilization/consult time
            acuity_factor = {1: 1.45, 2: 1.25, 3: 1.05, 4: 0.90, 5: 0.75}[prio]
            svc_min = float(np.clip(rng.gamma(shape=3.0, scale=(base_svc * acuity_factor) / 3.0), 4.0, 45.0))
            arrivals.append({
                "seq": idx,
                "arrival_min": current_min,
                "department": dept,
                "priority": prio,
                "service_min": svc_min,
            })

    fcfs_results = _simulate_policy(arrivals, dept_map, mode="fcfs")
    prio_results = _simulate_policy(arrivals, dept_map, mode="priority")

    def summarize(records: List[Dict[str, Any]]) -> Dict[str, Any]:
        waits = np.array([r["wait_min"] for r in records], dtype=np.float64)
        emerg_waits = np.array([r["wait_min"] for r in records if r["priority"] in (1, 2)], dtype=np.float64)
        p1_waits = np.array([r["wait_min"] for r in records if r["priority"] == 1], dtype=np.float64)
        routine_waits = np.array([r["wait_min"] for r in records if r["priority"] in (4, 5)], dtype=np.float64)
        by_prio = {}
        for p in range(1, 6):
            pw = [r["wait_min"] for r in records if r["priority"] == p]
            by_prio[f"P{p}"] = {
                "count": len(pw),
                "avg_wait_min": round(float(np.mean(pw)), 2) if pw else 0.0,
                "median_wait_min": round(float(np.median(pw)), 2) if pw else 0.0,
            }
        return {
            "average_wait_min": round(float(np.mean(waits)), 2) if len(waits) else 0.0,
            "median_wait_min": round(float(np.median(waits)), 2) if len(waits) else 0.0,
            "emergency_avg_wait_min": round(float(np.mean(emerg_waits)), 2) if len(emerg_waits) else 0.0,
            "emergency_median_wait_min": round(float(np.median(emerg_waits)), 2) if len(emerg_waits) else 0.0,
            "critical_p1_avg_wait_min": round(float(np.mean(p1_waits)), 2) if len(p1_waits) else 0.0,
            "routine_avg_wait_min": round(float(np.mean(routine_waits)), 2) if len(routine_waits) else 0.0,
            "by_priority": by_prio,
        }

    fcfs_sum = summarize(fcfs_results)
    prio_sum = summarize(prio_results)

    emerg_fcfs = fcfs_sum["emergency_avg_wait_min"]
    emerg_prio = prio_sum["emergency_avg_wait_min"]
    emerg_reduction_pct = (
        round(((emerg_fcfs - emerg_prio) / emerg_fcfs) * 100.0, 1) if emerg_fcfs > 0 else 0.0
    )

    p1_fcfs = fcfs_sum["critical_p1_avg_wait_min"]
    p1_prio = prio_sum["critical_p1_avg_wait_min"]
    p1_reduction_pct = round(((p1_fcfs - p1_prio) / p1_fcfs) * 100.0, 1) if p1_fcfs > 0 else 0.0

    # Department workload breakdown
    dept_workload = []
    for dept_name, cfg in dept_map.items():
        d_fcfs = [r for r in fcfs_results if r["department"] == dept_name]
        d_prio = [r for r in prio_results if r["department"] == dept_name]
        if not d_fcfs:
            continue
        d_emerg_fcfs = [r["wait_min"] for r in d_fcfs if r["priority"] in (1, 2)]
        d_emerg_prio = [r["wait_min"] for r in d_prio if r["priority"] in (1, 2)]
        total_service = sum(r["service_min"] for r in d_fcfs)
        horizon = max(r["finish_min"] for r in d_fcfs) - min(r["arrival_min"] for r in d_fcfs)
        util = min(100.0, round((total_service / max(horizon * cfg["servers"], 1.0)) * 100.0, 1))
        dept_workload.append({
            "department": dept_name,
            "doctors": cfg["servers"],
            "patient_count": len(d_fcfs),
            "fcfs_avg_wait_min": round(float(np.mean([r["wait_min"] for r in d_fcfs])), 2),
            "priority_avg_wait_min": round(float(np.mean([r["wait_min"] for r in d_prio])), 2),
            "fcfs_emergency_wait_min": round(float(np.mean(d_emerg_fcfs)), 2) if d_emerg_fcfs else 0.0,
            "priority_emergency_wait_min": round(float(np.mean(d_emerg_prio)), 2) if d_emerg_prio else 0.0,
            "estimated_utilization_pct": util,
        })

    return {
        "is_simulation": True,
        "simulation_notice": (
            "SIMULATION ESTIMATE ONLY — Discrete-event queueing simulation on synthetic/log arrivals. "
            "Not actual measured hospital patient outcomes."
        ),
        "arrival_source": arrival_source,
        "parameters": {
            "num_patients": len(arrivals),
            "arrival_rate_per_hour": arrival_rate_per_hour,
            "doctors_multiplier": doctors_multiplier,
            "seed": seed,
        },
        "fcfs": fcfs_sum,
        "mednex_priority": prio_sum,
        "estimated_improvement": {
            "emergency_wait_reduction_pct": emerg_reduction_pct,
            "critical_p1_wait_reduction_pct": p1_reduction_pct,
            "emergency_minutes_saved_avg": round(emerg_fcfs - emerg_prio, 2),
        },
        "department_workload": dept_workload,
    }


def _simulate_policy(
    arrivals: List[Dict[str, Any]],
    dept_map: Dict[str, Dict[str, Any]],
    mode: str,
) -> List[Dict[str, Any]]:
    """Exact non-preemptive multi-server priority / FCFS discrete-event simulator per department."""
    results: List[Dict[str, Any]] = []
    by_dept: Dict[str, List[Dict[str, Any]]] = {d: [] for d in dept_map}
    for item in arrivals:
        by_dept[item["department"]].append(item)

    for dept_name, dept_arrivals in by_dept.items():
        servers = dept_map[dept_name]["servers"]
        server_free_at = [0.0] * servers
        heapq.heapify(server_free_at)

        pending_heap: List[tuple] = []
        idx = 0
        n = len(dept_arrivals)
        dept_arrivals_sorted = sorted(dept_arrivals, key=lambda x: (x["arrival_min"], x["seq"]))

        while idx < n or pending_heap:
            if not pending_heap:
                next_arr = dept_arrivals_sorted[idx]
                key_prio = 0 if mode == "fcfs" else next_arr["priority"]
                heapq.heappush(pending_heap, (key_prio, next_arr["arrival_min"], next_arr["seq"], next_arr))
                idx += 1

            # Dispatch whenever earliest server is free or advance time to next arrival
            earliest_server = server_free_at[0]
            while idx < n and dept_arrivals_sorted[idx]["arrival_min"] <= earliest_server:
                arr = dept_arrivals_sorted[idx]
                key_prio = 0 if mode == "fcfs" else arr["priority"]
                heapq.heappush(pending_heap, (key_prio, arr["arrival_min"], arr["seq"], arr))
                idx += 1

            _, _, _, patient = heapq.heappop(pending_heap)
            server_ready = heapq.heappop(server_free_at)
            start_min = max(patient["arrival_min"], server_ready)
            wait_min = start_min - patient["arrival_min"]
            finish_min = start_min + patient["service_min"]
            heapq.heappush(server_free_at, finish_min)

            results.append({
                "seq": patient["seq"],
                "department": dept_name,
                "priority": patient["priority"],
                "arrival_min": patient["arrival_min"],
                "wait_min": wait_min,
                "finish_min": finish_min,
                "service_min": patient["service_min"],
            })

    return results
