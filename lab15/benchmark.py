import csv
import os
from math import ceil
from pathlib import Path
from time import perf_counter

from dotenv import load_dotenv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pymongo import MongoClient

load_dotenv()

MONGO_URI = os.environ["MONGO_URI"]
MONGO_ADMIN_URI = os.getenv("MONGO_ADMIN_URI") or MONGO_URI
MONGO_DB = os.getenv("MONGO_DB", "lab15_demo")

WARMUP = 30
OPS = 200
REPEATS = 3
OPT_INDEX_SPEC = [("courseId", 1), ("semester", 1), ("status", 1)]
OPT_INDEX_NAME = "courseId_1_semester_1_status_1"


def pct(lat_sorted, q):
    if not lat_sorted:
        return None
    return lat_sorted[ceil(q * len(lat_sorted)) - 1]


def get_explain(admin_db):
    exp = admin_db.command(
        "explain",
        {"find": "enrollments", "filter": {"courseId": 501, "semester": 5, "status": "active"}},
        verbosity="executionStats",
    )
    es = exp["executionStats"]
    stages = []
    cur = exp["queryPlanner"]["winningPlan"]
    while isinstance(cur, dict) and "stage" in cur:
        stages.append(cur["stage"])
        cur = cur.get("inputStage")
    return {
        "plan": " -> ".join(stages),
        "nReturned": es["nReturned"],
        "totalKeysExamined": es["totalKeysExamined"],
        "totalDocsExamined": es["totalDocsExamined"],
        "executionTimeMillis": es["executionTimeMillis"],
    }


def write_probe(coll, count=100):
    # замеряем 100 вставок и сразу удаляем пробные документы
    coll.delete_many({"_probe": True})
    lats = []
    t0 = perf_counter()
    for i in range(count):
        s = perf_counter()
        coll.insert_one({
            "source": "lab15",
            "studentId": 50000 + i,
            "courseId": 501 + (i % 30),
            "semester": 5,
            "status": "active",
            "_probe": True,
        })
        lats.append((perf_counter() - s) * 1000)
    sec = perf_counter() - t0
    coll.delete_many({"_probe": True})
    lats.sort()
    return {
        "ops_s": round(count / sec, 1),
        "p50": round(pct(lats, 0.5), 3),
        "p95": round(pct(lats, 0.95), 3),
    }


def run_pass(coll, mode, repeat_no):
    # прогрев
    for i in range(WARMUP):
        list(coll.find({"courseId": 501 + i % 30, "semester": 5, "status": "active"}))

    lat, errors, rows = [], 0, []
    start = perf_counter()
    for i in range(OPS):
        cid = 501 + i % 30
        t = perf_counter()
        ok = 1
        try:
            list(coll.find({"courseId": cid, "semester": 5, "status": "active"}))
            ms = (perf_counter() - t) * 1000
            lat.append(ms)
        except Exception:
            ms = (perf_counter() - t) * 1000
            ok = 0
            errors += 1
        rows.append({
            "mode": mode,
            "repeat": repeat_no,
            "op": i + 1,
            "course_id": cid,
            "latency_ms": round(ms, 3),
            "success": ok,
        })
    elapsed = perf_counter() - start
    lat.sort()
    summary = {
        "mode": mode,
        "repeat": repeat_no,
        "ops": OPS,
        "duration_s": round(elapsed, 4),
        "ops_s": round(len(lat) / elapsed, 1),
        "p50": round(pct(lat, 0.50), 3),
        "p95": round(pct(lat, 0.95), 3),
        "p99": round(pct(lat, 0.99), 3),
        "errors": errors,
    }
    return summary, rows, lat


def make_charts(summaries, pooled):
    Path("charts").mkdir(exist_ok=True)

    b_runs = [s for s in summaries if s["mode"] == "before_index"]
    a_runs = [s for s in summaries if s["mode"] == "after_index"]

    labels = ["Повтор 1", "Повтор 2", "Повтор 3", "Общий (600)"]
    b_p95 = [s["p95"] for s in b_runs] + [pooled["before_index"]["p95"]]
    a_p95 = [s["p95"] for s in a_runs] + [pooled["after_index"]["p95"]]

    x = list(range(len(labels)))
    w = 0.34
    plt.figure(figsize=(8.2, 4.4))
    bars1 = plt.bar([i - w / 2 for i in x], b_p95, width=w, color="#d62728", label="Без индекса (COLLSCAN)")
    bars2 = plt.bar([i + w / 2 for i in x], a_p95, width=w, color="#1f77b4", label="С индексом {courseId, semester, status}")
    for bar, val in zip(bars1, b_p95):
        plt.text(bar.get_x() + bar.get_width() / 2, val + max(b_p95) * 0.02, f"{val:.3f}", ha="center", va="bottom", fontsize=8.5, color="#9e1b1b")
    for bar, val in zip(bars2, a_p95):
        plt.text(bar.get_x() + bar.get_width() / 2, val + max(b_p95) * 0.02, f"{val:.3f}", ha="center", va="bottom", fontsize=8.5, color="#104e8b")
    plt.xticks(x, labels)
    plt.ylabel("P95, мс")
    plt.ylim(0, max(b_p95) * 1.24)
    plt.title("Задержка P95 запроса ведомости курса (до и после индекса)")
    plt.grid(True, axis="y", linestyle="--", alpha=0.45)
    plt.legend(loc="upper right", fontsize=8.5)
    plt.tight_layout()
    plt.savefig("charts/p95_comparison.png", dpi=200)
    plt.close()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.4, 4.1))

    m_labels = ["P50", "P95", "P99"]
    b_m = [pooled["before_index"]["p50"], pooled["before_index"]["p95"], pooled["before_index"]["p99"]]
    a_m = [pooled["after_index"]["p50"], pooled["after_index"]["p95"], pooled["after_index"]["p99"]]
    mx = [0, 1, 2]
    b1 = ax1.bar([i - w / 2 for i in mx], b_m, width=w, color="#d62728", label="До индекса")
    b2 = ax1.bar([i + w / 2 for i in mx], a_m, width=w, color="#1f77b4", label="После индекса")
    for bar, val in zip(b1, b_m):
        ax1.text(bar.get_x() + bar.get_width() / 2, val + max(b_m) * 0.02, f"{val:.2f}", ha="center", va="bottom", fontsize=8.5)
    for bar, val in zip(b2, a_m):
        ax1.text(bar.get_x() + bar.get_width() / 2, val + max(b_m) * 0.02, f"{val:.2f}", ha="center", va="bottom", fontsize=8.5)
    ax1.set_xticks(mx)
    ax1.set_xticklabels(m_labels)
    ax1.set_ylabel("Latency, мс")
    ax1.set_ylim(0, max(b_m) * 1.22)
    ax1.set_title("Процентили задержки (600 запросов)")
    ax1.grid(True, axis="y", linestyle="--", alpha=0.45)
    ax1.legend(fontsize=8.5)

    ops_vals = [pooled["before_index"]["ops_s"], pooled["after_index"]["ops_s"]]
    ob = ax2.bar(["Без индекса", "С индексом"], ops_vals, width=0.45, color=["#d62728", "#1f77b4"])
    for bar, val in zip(ob, ops_vals):
        ax2.text(bar.get_x() + bar.get_width() / 2, val + max(ops_vals) * 0.02, f"{val:.0f} op/s", ha="center", va="bottom", fontsize=9, fontweight="bold")
    ax2.set_ylabel("Успешных операций / с")
    ax2.set_ylim(0, max(ops_vals) * 1.2)
    ax2.set_title("Пропускная способность (ops/s)")
    ax2.grid(True, axis="y", linestyle="--", alpha=0.45)

    fig.tight_layout()
    fig.savefig("charts/ops_comparison.png", dpi=200)
    plt.close(fig)


def main():
    admin_client = MongoClient(MONGO_ADMIN_URI, serverSelectionTimeoutMS=3000)
    app_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)
    admin_db = admin_client[MONGO_DB]
    admin_coll = admin_db["enrollments"]
    app_coll = app_client[MONGO_DB]["enrollments"]

    app_client.admin.command("ping")
    total_docs = app_coll.count_documents({})
    print(f"MongoDB {admin_client.server_info()['version']} | {MONGO_DB}.enrollments | docs={total_docs}")

    # трогаем только вторичный индекс, unique не удаляем
    existing = [idx["name"] for idx in admin_coll.list_indexes()]
    if OPT_INDEX_NAME in existing:
        admin_coll.drop_index(OPT_INDEX_NAME)
    print("Индексы до теста:", [idx["name"] for idx in admin_coll.list_indexes()])

    print("\n--- До оптимизации (без индекса по courseId) ---")
    print("explain:", get_explain(admin_db))
    st_b = admin_db.command("collStats", "enrollments")
    print("indexSizes:", st_b["indexSizes"], "totalIndexSize:", st_b["totalIndexSize"])
    print("write probe (100 insert_one):", write_probe(app_coll))

    summaries, all_rows = [], []
    b_lats, b_dur = [], 0.0
    for r in range(1, REPEATS + 1):
        s, rows, lats = run_pass(app_coll, "before_index", r)
        summaries.append(s)
        all_rows.extend(rows)
        b_lats.extend(lats)
        b_dur += s["duration_s"]
        print(f"r={r}: dur={s['duration_s']:.4f}s ops/s={s['ops_s']:7.1f} P50={s['p50']:.3f} P95={s['p95']:.3f} P99={s['p99']:.3f} err={s['errors']}")

    b_lats.sort()
    pb = {
        "ops_s": round(len(b_lats) / b_dur, 1),
        "p50": round(pct(b_lats, 0.50), 3),
        "p95": round(pct(b_lats, 0.95), 3),
        "p99": round(pct(b_lats, 0.99), 3),
    }
    print(f"all (600): ops/s={pb['ops_s']:.1f} P50={pb['p50']:.3f} P95={pb['p95']:.3f} P99={pb['p99']:.3f}")

    t_idx = perf_counter()
    admin_coll.create_index(OPT_INDEX_SPEC, name=OPT_INDEX_NAME)
    print(f"\nИндекс {OPT_INDEX_NAME} создан за {(perf_counter() - t_idx) * 1000:.2f} мс")

    print("\n--- После оптимизации (с индексом {courseId: 1, semester: 1, status: 1}) ---")
    print("explain:", get_explain(admin_db))
    st_a = admin_db.command("collStats", "enrollments")
    print("indexSizes:", st_a["indexSizes"], "totalIndexSize:", st_a["totalIndexSize"])
    print("write probe (100 insert_one):", write_probe(app_coll))

    a_lats, a_dur = [], 0.0
    for r in range(1, REPEATS + 1):
        s, rows, lats = run_pass(app_coll, "after_index", r)
        summaries.append(s)
        all_rows.extend(rows)
        a_lats.extend(lats)
        a_dur += s["duration_s"]
        print(f"r={r}: dur={s['duration_s']:.4f}s ops/s={s['ops_s']:7.1f} P50={s['p50']:.3f} P95={s['p95']:.3f} P99={s['p99']:.3f} err={s['errors']}")

    a_lats.sort()
    pa = {
        "ops_s": round(len(a_lats) / a_dur, 1),
        "p50": round(pct(a_lats, 0.50), 3),
        "p95": round(pct(a_lats, 0.95), 3),
        "p99": round(pct(a_lats, 0.99), 3),
    }
    print(f"all (600): ops/s={pa['ops_s']:.1f} P50={pa['p50']:.3f} P95={pa['p95']:.3f} P99={pa['p99']:.3f}")

    cols = ["mode", "repeat", "op", "course_id", "latency_ms", "success"]
    with open("metrics.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=cols)
        writer.writeheader()
        writer.writerows(all_rows)

    make_charts(summaries, {"before_index": pb, "after_index": pa})

    drop_pct = (pb["p95"] - pa["p95"]) / pb["p95"] * 100
    print(f"\nИтог: P95 {pb['p95']:.3f} -> {pa['p95']:.3f} мс (-{drop_pct:.1f}%), ops/s {pb['ops_s']:.1f} -> {pa['ops_s']:.1f} (x{pa['ops_s'] / pb['ops_s']:.2f})")

    app_client.close()
    admin_client.close()


if __name__ == "__main__":
    main()
