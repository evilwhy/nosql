import os
import sys
import time
from dotenv import load_dotenv
from app import CourseService

load_dotenv()

MONGO_URI = os.environ["MONGO_URI"]
MONGO_RO_URI = os.environ["MONGO_RO_URI"]
MONGO_DB = os.getenv("MONGO_DB", "lab15_demo")


def check_outage_live():
    svc = CourseService(MONGO_URI, MONGO_DB, timeout_ms=1500)
    t0 = time.perf_counter()
    res = svc.get_student_enrollments(1001)
    dt = time.perf_counter() - t0
    svc.close()
    print(f"outage ({dt:.2f}s): ok={res['ok']}, error={res.get('error')}")
    assert not res["ok"] and res.get("error") == "db_unavailable"


def wait_recovery():
    t0 = time.perf_counter()
    while True:
        svc = CourseService(MONGO_URI, MONGO_DB, timeout_ms=1000)
        res = svc.get_student_enrollments(1001)
        svc.close()
        if res["ok"]:
            print(f"recovered in {time.perf_counter() - t0:.2f}s (записей: {len(res['items'])})")
            break
        time.sleep(0.2)


def run_tests():
    app_svc = CourseService(MONGO_URI, MONGO_DB, timeout_ms=2000)
    ro_svc = CourseService(MONGO_RO_URI, MONGO_DB, timeout_ms=2000)

    app_svc.delete_enrollment(9001, 501, 5)
    app_svc.delete_enrollment(9002, 501, 5)

    checks = []

    r1 = app_svc.enroll_student(9001, 501, 5)
    checks.append(("Создание записи", r1["ok"] is True, f"ok={r1['ok']}"))

    r2 = app_svc.enroll_student(9001, 501, 5)
    checks.append(("Повтор ключа (E11000)", not r2["ok"] and r2.get("code") == 11000, f"code={r2.get('code')}"))

    before = app_svc.get_student_enrollments(9001)["items"][0]["status"]
    upd = app_svc.update_enrollment_status(9001, 501, 5, "cancelled")
    after = app_svc.get_student_enrollments(9001)["items"][0]["status"]
    checks.append(("Чтение и изменение", before == "active" and upd.get("modified") == 1 and after == "cancelled", f"{before} -> {after}"))

    rem = app_svc.delete_enrollment(9001, 501, 5)
    left = len(app_svc.get_student_enrollments(9001)["items"])
    checks.append(("Удаление", rem.get("deleted") == 1 and left == 0, f"deleted={rem.get('deleted')}, left={left}"))

    ro_read = ro_svc.get_student_enrollments(1001)
    ro_write = ro_svc.enroll_student(9002, 501, 5)
    checks.append((
        "Запрещенная запись (ro_user)",
        ro_read["ok"] and not ro_write["ok"] and ro_write.get("code") == 13,
        f"read={len(ro_read.get('items', []))}, write={ro_write.get('error')} ({ro_write.get('code')})",
    ))

    # проверка контролируемой ошибки при закрытом порте
    bad = CourseService("mongodb://127.0.0.1:27099/lab15_demo", MONGO_DB, timeout_ms=1000)
    r6 = bad.get_student_enrollments(1001)
    bad.close()
    checks.append(("Недоступность БД", not r6["ok"] and r6.get("error") == "db_unavailable", f"error={r6.get('error')}"))

    app_svc.close()
    ro_svc.close()

    ok_cnt = 0
    for name, ok, info in checks:
        ok_cnt += int(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {info}")
    print(f"Итого: {ok_cnt}/{len(checks)}")
    if ok_cnt != len(checks):
        sys.exit(1)


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "outage":
        check_outage_live()
    elif arg == "recover":
        wait_recovery()
    else:
        run_tests()
