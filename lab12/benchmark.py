from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
import csv
import math
import os
import statistics

from dotenv import load_dotenv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from pymongo import MongoClient

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "nosql_lab12")
MONGO_COLLECTION = os.getenv("MONGO_COLLECTION", "books")
QUERY = {
    "categoryId": int(os.getenv("QUERY_CATEGORY_ID", "10")),
    "publishedYear": int(os.getenv("QUERY_PUBLISHED_YEAR", "2022")),
}
LIMIT = int(os.getenv("QUERY_LIMIT", "100"))
WARMUP = int(os.getenv("WARMUP", "40"))
N_REQUESTS = int(os.getenv("REQUESTS", "400"))
REPEATS = int(os.getenv("REPEATS", "3"))
WORKERS_LIST = [1, 4, 8]
INDEX_SPEC = [("categoryId", 1), ("publishedYear", 1)]
INDEX_NAME = "categoryId_1_publishedYear_1"

client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)
db = client[MONGO_DB]
coll = db[MONGO_COLLECTION]


def one():
    start = perf_counter()
    try:
        list(coll.find(QUERY).limit(LIMIT))
        return ((perf_counter() - start) * 1000, True)
    except Exception:
        return ((perf_counter() - start) * 1000, False)


def percentile(v, p):
    v = sorted(v)
    if not v:
        return float("nan")
    idx = (len(v) - 1) * p / 100
    lo, hi = math.floor(idx), math.ceil(idx)
    return v[lo] + (v[hi] - v[lo]) * (idx - lo)


def run(workers=4, n=N_REQUESTS):
    for _ in range(WARMUP):
        one()  # прогрев отдельно от замера

    t0 = perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda _: one(), range(n)))
    seconds = perf_counter() - t0

    lat = [ms for ms, ok in results if ok]
    success = len(lat)
    errors = n - success
    row = {
        "workers": workers,
        "requests": n,
        "success": success,
        "errors": errors,
        "error_rate_pct": round(errors / n * 100, 4),
        "duration_s": round(seconds, 4),
        "rps": round(success / seconds, 2),
        "mean_ms": round(statistics.mean(lat), 3) if lat else float("nan"),
        "p50_ms": round(percentile(lat, 50), 3),
        "p95_ms": round(percentile(lat, 95), 3),
        "p99_ms": round(percentile(lat, 99), 3),
    }
    return row, lat


def get_explain():
    exp = db.command(
        "explain",
        {"find": MONGO_COLLECTION, "filter": QUERY, "limit": LIMIT},
        verbosity="executionStats",
    )
    es = exp["executionStats"]
    wp = exp["queryPlanner"]["winningPlan"]
    stages = []
    cur = wp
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


def test_write_cost(count=200):
    # замеряем 200 вставок и сразу чистим за собой, чтобы коллекция не менялась
    coll.delete_many({"_probe": True})
    lats = []
    t0 = perf_counter()
    for i in range(count):
        s = perf_counter()
        coll.insert_one({
            "bookId": -(i + 1),
            "categoryId": (i % 20) + 1,
            "categoryName": "Probe",
            "publishedYear": 2015 + (i % 10),
            "title": f"Probe {i}",
            "authorId": 1,
            "pages": 200,
            "rating": 4.0,
            "copiesAvailable": 1,
            "isbn": f"978-0-{i:06d}-0",
            "_probe": True,
        })
        lats.append((perf_counter() - s) * 1000)
    sec = perf_counter() - t0
    coll.delete_many({"_probe": True})
    return {
        "write_rps": round(count / sec, 1),
        "p50_ms": round(percentile(lats, 50), 3),
        "p95_ms": round(percentile(lats, 95), 3),
    }


def make_charts(df):
    os.makedirs("charts", exist_ok=True)
    modes = [
        ("without_index", "Без индекса (COLLSCAN)", "#d62728", "o"),
        ("with_index", "С индексом {categoryId: 1, publishedYear: 1}", "#1f77b4", "s"),
    ]

    # график P95
    plt.figure(figsize=(8, 4.8))
    for mode, label, color, marker in modes:
        sub = df[df["mode"] == mode]
        med = sub.groupby("workers")["p95_ms"].median()
        plt.scatter(sub["workers"], sub["p95_ms"], color=color, alpha=0.35, s=30)
        plt.plot(med.index, med.values, marker=marker, linewidth=2, color=color, label=label)
        for w, val in med.items():
            plt.annotate(f"{val:.2f}", (w, val), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=9, color=color)

    plt.title("Задержка P95 по числу клиентов (медиана 3 повторов)")
    plt.xlabel("Параллельные клиенты (workers)")
    plt.ylabel("P95, мс")
    plt.xticks(WORKERS_LIST)
    plt.ylim(0, df["p95_ms"].max() * 1.18)
    plt.grid(True, linestyle="--", alpha=0.5)
    plt.legend()
    plt.tight_layout()
    plt.savefig("charts/p95_by_workers.png", dpi=200)
    plt.close()

    # график Throughput
    plt.figure(figsize=(8, 4.8))
    for mode, label, color, marker in modes:
        sub = df[df["mode"] == mode]
        med = sub.groupby("workers")["rps"].median()
        plt.scatter(sub["workers"], sub["rps"], color=color, alpha=0.35, s=30)
        plt.plot(med.index, med.values, marker=marker, linewidth=2, color=color, label=label)
        for w, val in med.items():
            plt.annotate(f"{val:.0f}", (w, val), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=9, color=color)

    plt.title("Пропускная способность (RPS) по числу клиентов")
    plt.xlabel("Параллельные клиенты (workers)")
    plt.ylabel("Throughput, RPS")
    plt.xticks(WORKERS_LIST)
    plt.ylim(0, df["rps"].max() * 1.25)
    plt.grid(True, linestyle="--", alpha=0.5)
    plt.legend(loc="upper left")
    plt.tight_layout()
    plt.savefig("charts/throughput_by_workers.png", dpi=200)
    plt.close()


def main():
    docs = coll.count_documents({})
    print(f"MongoDB {client.server_info()['version']} | {MONGO_DB}.{MONGO_COLLECTION} | docs={docs}")
    if docs < 5000:
        raise RuntimeError("Сначала запустите seed.py")

    all_rows = []
    pooled = {}

    # 1. Базовый тест без составного индекса
    if INDEX_NAME in [idx["name"] for idx in coll.list_indexes()]:
        coll.drop_index(INDEX_NAME)

    print("\n--- Без индекса ---")
    print("explain:", get_explain())
    st = db.command("collStats", MONGO_COLLECTION)
    print("indexSizes:", st["indexSizes"], "totalIndexSize:", st["totalIndexSize"])
    print("write probe (200 insert_one):", test_write_cost())

    for w in WORKERS_LIST:
        pooled[("without_index", w)] = []
        for r in range(1, REPEATS + 1):
            row, raw = run(workers=w)
            pooled[("without_index", w)].extend(raw)
            row = {"mode": "without_index", "repeat": r, **row}
            all_rows.append(row)
            print(f"w={w} r={r}: RPS={row['rps']:7.1f} P50={row['p50_ms']:6.3f} P95={row['p95_ms']:6.3f} P99={row['p99_ms']:6.3f} err={row['errors']}")

    # 2. Создаём составной индекс и повторяем на тех же данных
    t_idx = perf_counter()
    coll.create_index(INDEX_SPEC, name=INDEX_NAME)
    print(f"\nИндекс {INDEX_NAME} создан за {(perf_counter() - t_idx) * 1000:.2f} мс")

    print("\n--- С индексом ---")
    print("explain:", get_explain())
    st = db.command("collStats", MONGO_COLLECTION)
    print("indexSizes:", st["indexSizes"], "totalIndexSize:", st["totalIndexSize"])
    print("write probe (200 insert_one):", test_write_cost())

    for w in WORKERS_LIST:
        pooled[("with_index", w)] = []
        for r in range(1, REPEATS + 1):
            row, raw = run(workers=w)
            pooled[("with_index", w)].extend(raw)
            row = {"mode": "with_index", "repeat": r, **row}
            all_rows.append(row)
            print(f"w={w} r={r}: RPS={row['rps']:7.1f} P50={row['p50_ms']:6.3f} P95={row['p95_ms']:6.3f} P99={row['p99_ms']:6.3f} err={row['errors']}")

    # Сохраняем CSV
    cols = ["mode", "workers", "repeat", "requests", "success", "errors", "error_rate_pct", "duration_s", "rps", "mean_ms", "p50_ms", "p95_ms", "p99_ms"]
    with open("results.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=cols)
        writer.writeheader()
        writer.writerows(all_rows)

    df = pd.DataFrame(all_rows)
    make_charts(df)

    # Итог по медиане 3 запусков и по объединённым сырым задержкам
    print("\n--- Сравнение (медиана 3 запусков / pooled P95 по 1200 запросам) ---")
    for w in WORKERS_LIST:
        b = df[(df["mode"] == "without_index") & (df["workers"] == w)]
        a = df[(df["mode"] == "with_index") & (df["workers"] == w)]
        p95_b, p95_a = b["p95_ms"].median(), a["p95_ms"].median()
        rps_b, rps_a = b["rps"].median(), a["rps"].median()
        pool_b = percentile(pooled[("without_index", w)], 95)
        pool_a = percentile(pooled[("with_index", w)], 95)
        impr = (p95_b - p95_a) / p95_b * 100
        impr_pool = (pool_b - pool_a) / pool_b * 100
        print(
            f"w={w}: P95 {p95_b:.3f} -> {p95_a:.3f} мс (-{impr:.1f}%) | "
            f"pooled P95 {pool_b:.3f} -> {pool_a:.3f} мс (-{impr_pool:.1f}%) | "
            f"RPS {rps_b:.1f} -> {rps_a:.1f} (x{rps_a / rps_b:.1f})"
        )

    client.close()


if __name__ == "__main__":
    main()
