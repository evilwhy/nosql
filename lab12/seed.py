import os
import random
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "nosql_lab12")
MONGO_COLLECTION = os.getenv("MONGO_COLLECTION", "books")
SEED = int(os.getenv("SEED", "42"))
DOC_COUNT = int(os.getenv("DOC_COUNT", "20000"))

CATEGORIES = [
    "Программирование", "Базы данных", "Алгоритмы", "Математика", "Физика",
    "История", "Экономика", "Философия", "Психология", "Лингвистика",
    "Художественная литература", "Фантастика", "Биографии", "Архитектура", "Дизайн",
    "Сети", "Машинное обучение", "Безопасность", "Биология", "Право",
]


def main():
    random.seed(SEED)
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)
    print("MongoDB:", client.server_info()["version"])

    coll = client[MONGO_DB][MONGO_COLLECTION]
    coll.drop()  # только учебная коллекция

    rows = []
    for i in range(DOC_COUNT):
        cat_id = random.randint(1, 20)
        year = random.randint(2015, 2024)
        rows.append({
            "bookId": i + 1,
            "categoryId": cat_id,
            "categoryName": CATEGORIES[cat_id - 1],
            "publishedYear": year,
            "title": f"Book {i + 1}",
            "authorId": random.randint(1, 300),
            "pages": random.randint(120, 850),
            "rating": round(random.uniform(3.0, 5.0), 1),
            "copiesAvailable": random.randint(0, 15),
            "isbn": f"978-5-{100000 + i:06d}-{i % 10}",
        })

    coll.insert_many(rows)
    total = coll.count_documents({})
    matched = coll.count_documents({"categoryId": 10, "publishedYear": 2022})
    print(f"seed={SEED}, документов: {total}, по фильтру AP-01: {matched}")
    print("пример:", coll.find_one({"bookId": 1}, {"_id": 0}))
    client.close()


if __name__ == "__main__":
    main()
