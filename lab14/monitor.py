import csv
import os
import random
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pymongo import MongoClient

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "lab14_monitoring")
MONGO_COLLECTION = os.getenv("MONGO_COLLECTION", "books")
DOC_COUNT = int(os.getenv("DOC_COUNT", "1000"))
REQUESTS = int(os.getenv("REQUESTS", "240"))
WARMUP = int(os.getenv("WARMUP", "25"))
REPEATS = int(os.getenv("REPEATS", "3"))
SEED = int(os.getenv("SEED", "14"))

INDEX_SPEC = [("source", 1), ("book_id", 1)]
INDEX_NAME = "source_1_book_id_1"

CATEGORIES = [
    "Информатика", "Базы данных", "Алгоритмы", "Математика", "Сети",
    "Операционные системы", "Архитектура ЭВМ", "Системный анализ",
    "Программирование", "Безопасность",
]


def pct(values, q):
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, max(0, int((len(s) - 1) * q + 0.5)))]


def get_explain(db, book_id=25):
    exp = db.command(
        "explain",
        {"find": MONGO_COLLECTION, "filter": {"source": "lab14", "book_id": book_id}},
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


def get_server_status(client):
    try:
        st = client.admin.command("serverStatus")
        return {
            "connections": st["connections"],
            "opcounters": st["opcounters"],
            "mem": st["mem"],
        }
    except Exception as e:
        return {"restricted": str(e)}


def run_pass(coll, phase, run_no):
    # прогрев отдельно от замера
    for i in range(WARMUP):
        coll.find_one({"source": "lab14", "book_id": (i * 13) % DOC_COUNT})

    random.seed(SEED)
    rows = []
    t_start = time.perf_counter()

    for _ in range(REQUESTS):
        book_id = random.randrange(DOC_COUNT)
        started = time.perf_counter()
        success = 1
        try:
            doc = coll.find_one({"source": "lab14", "book_id": book_id})
            if doc is None:
                success = 0
        except Exception:
            success = 0
        elapsed_ms = (time.perf_counter() - started) * 1000
        rows.append({
            "phase": phase,
            "run": run_no,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "book_id": book_id,
            "latency_ms": round(elapsed_ms, 3),
            "success": success,
        })

    duration_s = time.perf_counter() - t_start
    return rows, duration_s


def calc_stats(rows, duration_s):
    lat = [float(r["latency_ms"]) for r in rows if int(r["success"]) == 1]
    errors = len(rows) - len(lat)
    err_rate = errors / len(rows) * 100 if rows else 0.0
    rps = len(lat) / duration_s if duration_s > 0 else 0.0
    return {
        "requests": len(rows),
        "errors": errors,
        "error_rate": round(err_rate, 2),
        "duration_s": round(duration_s, 4),
        "rps": round(rps, 1),
        "mean": round(statistics.mean(lat), 3) if lat else None,
        "p50": round(pct(lat, 0.50), 3) if lat else None,
        "p95": round(pct(lat, 0.95), 3) if lat else None,
        "p99": round(pct(lat, 0.99), 3) if lat else None,
    }


def make_charts(rows):
    Path("charts").mkdir(exist_ok=True)

    before = [float(r["latency_ms"]) for r in rows if r["phase"] == "before_index" and r["success"] == "1"]
    after = [float(r["latency_ms"]) for r in rows if r["phase"] == "after_index" and r["success"] == "1"]
    p50_b, p95_b = pct(before, 0.50), pct(before, 0.95)
    p50_a, p95_a = pct(after, 0.50), pct(after, 0.95)

    # 1. Задержка успешных запросов по порядку
    plt.figure(figsize=(8.2, 4.3))
    plt.plot(range(1, len(before) + 1), before, color="#d62728", linewidth=0.9, alpha=0.85,
             label=f"Без индекса (COLLSCAN, P95={p95_b:.3f} мс)")
    plt.plot(range(1, len(after) + 1), after, color="#1f77b4", linewidth=0.9, alpha=0.9,
             label=f"С индексом {{source: 1, book_id: 1}} (P95={p95_a:.3f} мс)")
    plt.axhline(p95_b, color="#d62728", linestyle="--", linewidth=1, alpha=0.7)
    plt.axhline(p95_a, color="#1f77b4", linestyle="--", linewidth=1, alpha=0.7)
    y_top = max(pct(before, 0.99), p95_b) * 1.45
    plt.ylim(0, y_top)
    for sep in range(REQUESTS, len(before), REQUESTS):
        plt.axvline(sep, color="#888888", linestyle=":", linewidth=0.9, alpha=0.7)
    for i in range(REPEATS):
        plt.text(i * REQUESTS + REQUESTS / 2, y_top * 0.04, f"Повтор {i + 1}",
                 ha="center", va="bottom", fontsize=8.5, color="#555555")
    plt.xlabel(f"Номер запроса ({REPEATS} повтора по {REQUESTS} чтений)")
    plt.ylabel("Latency, мс")
    plt.title("Задержка успешных запросов (поиск книги по book_id)")
    plt.grid(True, linestyle="--", alpha=0.45)
    plt.legend(loc="upper right", fontsize=8.5)
    plt.tight_layout()
    plt.savefig("charts/latency.png", dpi=200)
    plt.close()

    # 2. Гистограмма распределения задержек
    hi = max(pct(before, 0.99), p95_b) * 1.25
    plt.figure(figsize=(8.2, 4.3))
    plt.hist([v for v in before if v <= hi], bins=25, range=(0, hi), color="#d62728",
             alpha=0.55, edgecolor="#8b1a1a", linewidth=0.5,
             label=f"Без индекса (P50={p50_b:.3f}, P95={p95_b:.3f} мс)")
    plt.hist([v for v in after if v <= hi], bins=25, range=(0, hi), color="#1f77b4",
             alpha=0.65, edgecolor="#104e8b", linewidth=0.5,
             label=f"С индексом (P50={p50_a:.3f}, P95={p95_a:.3f} мс)")
    plt.axvline(p95_b, color="#d62728", linestyle="--", linewidth=1.2)
    plt.axvline(p95_a, color="#1f77b4", linestyle="--", linewidth=1.2)
    plt.xlabel("Latency, мс")
    plt.ylabel("Число запросов")
    plt.title("Распределение задержек успешных запросов")
    plt.grid(True, axis="y", linestyle="--", alpha=0.45)
    plt.legend(loc="upper right", fontsize=8.5)
    plt.tight_layout()
    plt.savefig("charts/histogram.png", dpi=200)
    plt.close()

    # 3. Успех / Ошибка
    total = len(rows)
    errors = sum(r["success"] != "1" for r in rows)
    ok = total - errors
    err_rate = errors / total * 100 if total else 0.0

    plt.figure(figsize=(6.6, 4.1))
    bars = plt.bar(["Успех", "Ошибка"], [ok, errors], color=["#2ca02c", "#d62728"], width=0.48)
    for bar, val in zip(bars, [ok, errors]):
        plt.text(bar.get_x() + bar.get_width() / 2, val + total * 0.02,
                 f"{val} ({val / total * 100:.2f}%)", ha="center", va="bottom",
                 fontsize=10, fontweight="bold")
    plt.ylim(0, total * 1.18)
    plt.ylabel("Запросы")
    plt.title(f"Успешные и ошибочные запросы (error rate = {err_rate:.2f}%)", fontsize=11)
    plt.grid(True, axis="y", linestyle="--", alpha=0.45)
    plt.tight_layout()
    plt.savefig("charts/results.png", dpi=200)
    plt.close()


def main():
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)
    client.admin.command("ping")
    print(f"MongoDB {client.server_info()['version']} | {MONGO_DB}.{MONGO_COLLECTION}")

    db = client[MONGO_DB]
    coll = db[MONGO_COLLECTION]

    # чистим только учебные документы source=lab14
    coll.delete_many({"source": "lab14"})
    docs = [
        {
            "source": "lab14",
            "book_id": i,
            "title": f"Book {i + 1}",
            "category": CATEGORIES[i % len(CATEGORIES)],
            "published_year": 2015 + (i % 12),
            "pages": 160 + ((i * 37) % 540),
            "available_copies": 1 + (i % 6),
            "status": "ok",
        }
        for i in range(DOC_COUNT)
    ]
    coll.insert_many(docs)
    print(f"Загружено книг: {len(docs)}")

    if INDEX_NAME in [idx["name"] for idx in coll.list_indexes()]:
        coll.drop_index(INDEX_NAME)

    print("serverStatus до:", get_server_status(client))
    print("explain до:", get_explain(db))
    st_before = db.command("collStats", MONGO_COLLECTION)
    print("collStats до:", {"count": st_before["count"], "size": st_before["size"], "indexSizes": st_before["indexSizes"]})

    all_rows = []

    print(f"\n--- Без индекса ({REPEATS} повтора x {REQUESTS} запросов, warmup={WARMUP}) ---")
    before_rows, before_dur = [], 0.0
    for r in range(1, REPEATS + 1):
        rows, dur = run_pass(coll, "before_index", r)
        s = calc_stats(rows, dur)
        all_rows.extend(rows)
        before_rows.extend(rows)
        before_dur += dur
        print(f"r={r}: dur={s['duration_s']:.4f}s RPS={s['rps']:7.1f} mean={s['mean']:.3f} P50={s['p50']:.3f} P95={s['p95']:.3f} P99={s['p99']:.3f} err={s['errors']}")
    sb = calc_stats(before_rows, before_dur)
    print(f"all: dur={sb['duration_s']:.4f}s RPS={sb['rps']:7.1f} mean={sb['mean']:.3f} P50={sb['p50']:.3f} P95={sb['p95']:.3f} P99={sb['p99']:.3f} err={sb['errors']} ({sb['error_rate']}%)")

    t_idx = time.perf_counter()
    coll.create_index(INDEX_SPEC, name=INDEX_NAME)
    print(f"\nИндекс {INDEX_NAME} создан за {(time.perf_counter() - t_idx) * 1000:.2f} мс")
    print("explain после:", get_explain(db))
    st_after = db.command("collStats", MONGO_COLLECTION)
    print("collStats после:", {"count": st_after["count"], "size": st_after["size"], "indexSizes": st_after["indexSizes"], "totalIndexSize": st_after["totalIndexSize"]})

    print(f"\n--- С индексом ({REPEATS} повтора x {REQUESTS} запросов, warmup={WARMUP}) ---")
    after_rows, after_dur = [], 0.0
    for r in range(1, REPEATS + 1):
        rows, dur = run_pass(coll, "after_index", r)
        s = calc_stats(rows, dur)
        all_rows.extend(rows)
        after_rows.extend(rows)
        after_dur += dur
        print(f"r={r}: dur={s['duration_s']:.4f}s RPS={s['rps']:7.1f} mean={s['mean']:.3f} P50={s['p50']:.3f} P95={s['p95']:.3f} P99={s['p99']:.3f} err={s['errors']}")
    sa = calc_stats(after_rows, after_dur)
    print(f"all: dur={sa['duration_s']:.4f}s RPS={sa['rps']:7.1f} mean={sa['mean']:.3f} P50={sa['p50']:.3f} P95={sa['p95']:.3f} P99={sa['p99']:.3f} err={sa['errors']} ({sa['error_rate']}%)")

    print("\nserverStatus после:", get_server_status(client))

    cols = ["phase", "run", "timestamp", "book_id", "latency_ms", "success"]
    with open("metrics.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=cols)
        writer.writeheader()
        writer.writerows(all_rows)

    with open("metrics.csv", encoding="utf-8") as f:
        loaded = list(csv.DictReader(f))
    make_charts(loaded)

    p95_drop = (sb["p95"] - sa["p95"]) / sb["p95"] * 100
    print(f"\nИтог: P95 {sb['p95']:.3f} -> {sa['p95']:.3f} мс (-{p95_drop:.1f}%), RPS {sb['rps']:.1f} -> {sa['rps']:.1f} (x{sa['rps'] / sb['rps']:.2f})")
    client.close()


if __name__ == "__main__":
    main()
