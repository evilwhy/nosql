import os
from datetime import datetime, timezone
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, OperationFailure, PyMongoError

load_dotenv()


class CourseService:
    def __init__(self, uri, db_name="lab15_demo", timeout_ms=2000):
        self.client = MongoClient(uri, serverSelectionTimeoutMS=timeout_ms)
        self.db = self.client[db_name]
        self.courses = self.db["courses"]
        self.enrollments = self.db["enrollments"]

    def close(self):
        self.client.close()

    def _run(self, fn):
        try:
            return fn()
        except DuplicateKeyError:
            return {"ok": False, "error": "duplicate", "code": 11000}
        except OperationFailure as e:
            return {"ok": False, "error": "unauthorized", "code": e.code}
        except PyMongoError:
            return {"ok": False, "error": "db_unavailable"}

    def ping(self):
        return self._run(lambda: (self.client.admin.command("ping"), {"ok": True})[1])

    def enroll_student(self, student_id, course_id, semester):
        doc = {
            "source": "lab15",
            "studentId": student_id,
            "courseId": course_id,
            "semester": semester,
            "status": "active",
            "createdAt": datetime.now(timezone.utc),
        }
        return self._run(lambda: {"ok": True, "inserted_id": str(self.enrollments.insert_one(doc).inserted_id)})

    def get_student_enrollments(self, student_id):
        return self._run(lambda: {"ok": True, "items": list(self.enrollments.find({"studentId": student_id}, {"_id": 0}))})

    def update_enrollment_status(self, student_id, course_id, semester, new_status):
        def _upd():
            res = self.enrollments.update_one(
                {"studentId": student_id, "courseId": course_id, "semester": semester},
                {"$set": {"status": new_status, "updatedAt": datetime.now(timezone.utc)}},
            )
            return {"ok": True, "matched": res.matched_count, "modified": res.modified_count}
        return self._run(_upd)

    def delete_enrollment(self, student_id, course_id, semester):
        def _del():
            res = self.enrollments.delete_one(
                {"studentId": student_id, "courseId": course_id, "semester": semester}
            )
            return {"ok": True, "deleted": res.deleted_count}
        return self._run(_del)

    def get_course_roster(self, course_id, semester, status="active"):
        def _roster():
            items = list(self.enrollments.find(
                {"courseId": course_id, "semester": semester, "status": status},
                {"_id": 0, "studentId": 1, "courseId": 1, "semester": 1, "status": 1},
            ))
            return {"ok": True, "count": len(items), "items": items}
        return self._run(_roster)

    def get_top_courses(self, semester=5, limit=5):
        pipeline = [
            {"$match": {"semester": semester, "status": "active"}},
            {"$group": {"_id": "$courseId", "activeStudents": {"$sum": 1}}},
            {"$sort": {"activeStudents": -1, "_id": 1}},
            {"$limit": limit},
        ]
        return self._run(lambda: {"ok": True, "items": list(self.enrollments.aggregate(pipeline))})


def main():
    svc = CourseService(os.environ["MONGO_URI"], os.getenv("MONGO_DB", "lab15_demo"))
    print("ping:", svc.ping())

    svc.delete_enrollment(9999, 501, 5)
    print("create:", svc.enroll_student(9999, 501, 5))
    print("duplicate:", svc.enroll_student(9999, 501, 5))
    print("read:", svc.get_student_enrollments(9999))
    print("update:", svc.update_enrollment_status(9999, 501, 5, "cancelled"))
    print("after update:", svc.get_student_enrollments(9999))
    print("delete:", svc.delete_enrollment(9999, 501, 5))
    print("after delete:", svc.get_student_enrollments(9999))

    roster = svc.get_course_roster(501, 5)
    print(f"roster 501/sem5: {roster['count']} активных")
    print("top-5 sem5:", svc.get_top_courses(5, 5))
    svc.close()


if __name__ == "__main__":
    main()
