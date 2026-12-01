import hashlib
import random
from collections import Counter

N, Q, SHARDS = 12000, 30000, 3


def stable_hash(value):
    digest = hashlib.sha256(str(value).encode()).digest()
    return int.from_bytes(digest[:8], "big")


def low_card_city(row):
    return row["cityId"] % SHARDS


def hashed_driver(row):
    return stable_hash(row["driverId"]) % SHARDS


def range_trip(row):
    return min(row["tripId"] // (N // SHARDS), SHARDS - 1)


def compound_driver_day(row):
    return stable_hash(f"{row['driverId']}:{row['dayBucket']}") % SHARDS


def metrics(counts):
    total = sum(counts)
    shares = [round(c / total * 100, 1) for c in counts]
    max_mean = round(max(counts) / (total / SHARDS), 2)
    max_min = round(max(counts) / min(counts), 2) if min(counts) > 0 else float("inf")
    return shares, max_mean, max_min


def describe(name, rows, assign, requests):
    docs = Counter(assign(r) for r in rows)
    load = Counter(assign(r) for r in requests)
    d = [docs[i] for i in range(SHARDS)]
    q = [load[i] for i in range(SHARDS)]
    d_sh, d_mm, d_mmin = metrics(d)
    q_sh, q_mm, q_mmin = metrics(q)
    print(
        f"{name:28s} | docs={d} ({d_sh}) max/mean={d_mm} max/min={d_mmin} | "
        f"queries={q} ({q_sh}) max/mean={q_mm} max/min={q_mmin}"
    )
    return {"name": name, "docs": d, "queries": q, "q_max_mean": q_mm}


def build_chart(results):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return

    keys = ["cityId", "hashed_driver", "range_trip"]
    labels = ["cityId\n(low-card)", "driverId\n(hashed)", "tripId\n(ranged)"]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.4), sharey=True)
    x = range(len(keys))
    width = 0.25
    shard_colors = ["#1f77b4", "#ff7f0e", "#2ca02c"]
    shard_names = ["Shard A", "Shard B", "Shard C"]

    for ax, mode, title in [
        (axes[0], "uniform", "Режим uniform (равномерная нагрузка)"),
        (axes[1], "hot", "Режим hot (60% запросов к cityId=0)"),
    ]:
        for s in range(SHARDS):
            vals = [results[f"{k}/{mode}"]["queries"][s] for k in keys]
            pos = [i + (s - 1) * width for i in x]
            bars = ax.bar(pos, vals, width=width, label=shard_names[s], color=shard_colors[s])
            for bar, v in zip(bars, vals):
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    v + 350,
                    f"{v / 1000:.1f}k",
                    ha="center",
                    va="bottom",
                    fontsize=8,
                )
        ax.axhline(Q / SHARDS, color="#555555", linestyle="--", linewidth=1, label="Идеал (10k)" if mode == "uniform" else None)
        ax.set_title(title, fontsize=10.5)
        ax.set_xticks(list(x))
        ax.set_xticklabels(labels, fontsize=9.5)
        ax.set_ylim(0, 26500)
        ax.grid(True, axis="y", linestyle="--", alpha=0.45)

    axes[0].set_ylabel("Количество запросов (из 30 000)")
    axes[0].legend(fontsize=8.5, loc="upper right")
    fig.suptitle("Распределение запросов по шардам (Вариант 3 - Такси, seed=42)", fontsize=11.5)
    fig.tight_layout()
    fig.savefig("load_distribution.png", dpi=200)
    plt.close(fig)


def main():
    # --- Базовый эксперимент (шаги 1-2): равномерные города ---
    random.seed(42)
    rows = [
        dict(driverId=i % 2500, cityId=i % 5, tripId=i, dayBucket=i // 400)
        for i in range(N)
    ]
    uniform = random.choices(rows, k=Q)
    hot_rows = [r for r in rows if r["cityId"] == 0]
    hot = [
        random.choice(hot_rows) if random.random() < 0.6 else random.choice(rows)
        for _ in range(Q)
    ]

    print("=== Базовый набор данных (12 000 поездок, 5 городов равномерно, seed=42) ===")
    base_results = {}
    for name, fn in [
        ("cityId", low_card_city),
        ("hashed_driver", hashed_driver),
        ("range_trip", range_trip),
    ]:
        base_results[f"{name}/uniform"] = describe(f"{name}/uniform", rows, fn, uniform)
        base_results[f"{name}/hot"] = describe(f"{name}/hot", rows, fn, hot)

    build_chart(base_results)

    # --- Шаг 4: перекос данных (80% поездок в одном городе cityId=0) + составной ключ ---
    random.seed(42)
    rows_skew = [
        dict(
            driverId=i % 2500,
            cityId=0 if (i % 5) < 4 else 1 + ((i // 5) % 4),
            tripId=i,
            dayBucket=i // 400,
        )
        for i in range(N)
    ]
    uniform_skew = random.choices(rows_skew, k=Q)
    hot_skew_rows = [r for r in rows_skew if r["cityId"] == 0]
    hot_skew = [
        random.choice(hot_skew_rows) if random.random() < 0.6 else random.choice(rows_skew)
        for _ in range(Q)
    ]

    uniq_drivers = len({r["driverId"] for r in rows_skew})
    uniq_pairs = len({(r["driverId"], r["dayBucket"]) for r in rows_skew})
    print(f"\n=== Шаг 4: 80% записей в cityId=0 (уникальных driverId={uniq_drivers}, пар driverId+dayBucket={uniq_pairs}) ===")
    for name, fn in [
        ("cityId", low_card_city),
        ("hashed_driver", hashed_driver),
        ("range_trip", range_trip),
        ("driverId+dayBucket", compound_driver_day),
    ]:
        describe(f"{name}/uniform", rows_skew, fn, uniform_skew)
        describe(f"{name}/hot", rows_skew, fn, hot_skew)

    # Проверка записи нового потока поездок (последние 3000 монотонных tripId)
    new_writes = rows[-3000:]
    print("\n=== Запись нового потока (последние 3 000 поездок по tripId) ===")
    for name, fn in [
        ("cityId", low_card_city),
        ("hashed_driver", hashed_driver),
        ("range_trip", range_trip),
        ("driverId+dayBucket", compound_driver_day),
    ]:
        w_cnt = Counter(fn(r) for r in new_writes)
        wc = [w_cnt[i] for i in range(SHARDS)]
        w_sh, w_mm, w_mmin = metrics(wc)
        print(f"{name:20s} | writes={wc} ({w_sh}) max/mean={w_mm} max/min={w_mmin}")


if __name__ == "__main__":
    main()
