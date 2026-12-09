import os
import random
from datetime import datetime, timezone
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

MONGO_ADMIN_URI = os.getenv("MONGO_ADMIN_URI") or os.environ["MONGO_URI"]
MONGO_DB = os.getenv("MONGO_DB", "lab15_demo")
DOC_COUNT = int(os.getenv("DOC_COUNT", "3000"))
SEED = int(os.getenv("SEED", "15"))

DEPARTMENTS = ["ИС", "ВТиПО", "Математика", "Экономика", "Кибербезопасность"]
COURSE_TITLES = [
    "NoSQL базы данных", "Алгоритмы и структуры данных", "Операционные системы",
    "Компьютерные сети", "Веб-разработка", "Системный анализ", "Машинное обучение",
    "Защита информации", "Архитектура ЭВМ", "Проектирование БД",
    "Облачные вычисления", "Тестирование ПО", "Разработка на Python",
    "Распределенные системы", "Инженерия данных",
]


def main():
    random.seed(SEED)
    client = MongoClient(MONGO_ADMIN_URI, serverSelectionTimeoutMS=3000)
    print("MongoDB:", client.server_info()["version"])

    db = client[MONGO_DB]
    courses = db["courses"]
    enrollments = db["enrollments"]

    courses.delete_many({"source": "lab15"})
    enrollments.delete_many({"source": "lab15"})

    courses.create_index([("courseId", 1)], unique=True, name="courseId_unique")
    enrollments.create_index(
        [("studentId", 1), ("courseId", 1), ("semester", 1)],
        unique=True,
        name="student_course_semester_unique",
    )

    now = datetime.now(timezone.utc)
    course_docs = []
    for i in range(30):
        cid = 501 + i
        course_docs.append({
            "source": "lab15",
            "courseId": cid,
            "code": f"CS-{cid}",
            "title": f"{COURSE_TITLES[i % len(COURSE_TITLES)]} ({(i // len(COURSE_TITLES)) + 1})",
            "department": DEPARTMENTS[i % len(DEPARTMENTS)],
            "credits": 3 + (i % 3),
            "capacity": 120,
        })
    courses.insert_many(course_docs)

    seen = set()
    enroll_docs = []
    statuses = ["active", "active", "active", "completed", "cancelled"]
    while len(enroll_docs) < DOC_COUNT:
        sid = random.randint(1001, 1200)
        cid = random.randint(501, 530)
        sem = random.choice([4, 5, 6])
        key = (sid, cid, sem)
        if key in seen:
            continue
        seen.add(key)
        enroll_docs.append({
            "source": "lab15",
            "studentId": sid,
            "courseId": cid,
            "semester": sem,
            "status": random.choice(statuses),
            "createdAt": now,
        })

    enrollments.insert_many(enroll_docs)
    active_s5 = enrollments.count_documents({"courseId": 501, "semester": 5, "status": "active"})
    print(f"seed={SEED}, courses={courses.count_documents({})}, enrollments={enrollments.count_documents({})}")
    print(f"активных записей на courseId=501, semester=5: {active_s5}")
    print("пример enrollment:", enrollments.find_one({"source": "lab15"}, {"_id": 0}))
    client.close()


if __name__ == "__main__":
    main()
