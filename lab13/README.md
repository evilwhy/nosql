# Лабораторная работа №13

Дисциплина: Проектирование и применение NoSQL-технологий

Тема: Настройка ролей и проверка минимальных привилегий

Вариант 3 - Общежитие (база `dorm_lab13`: рабочая коллекция `residents`, защищенная `payments`, журнал `audit_events`).

## Цель

Применить принцип минимальных привилегий (least privilege) в локальной MongoDB с включенной авторизацией, создать пользовательские роли (`dormViewer`, `dormEditor`, `dormAuditor`) на уровне конкретных коллекций и проверить разграничение прав позитивными и негативными тестами.

## Стенд (без паролей)

MacBook Air, Apple M3, 8 GB, macOS 27.0.1. Docker 29.8.2 (OrbStack). Изолированный контейнер `mongo-rbac-lab` на `mongo:8.0.4` (`mongosh 2.3.8`), порт проброшен только на `127.0.0.1:27018:27017`. Учетные данные администратора передаются через локальный `.env` (исключен из Git, в репозитории только `.env.example` с плейсхолдерами).

Запуск контейнера:
```bash
cp lab13/.env.example lab13/.env   # задать локальный пароль в .env
docker run -d --name mongo-rbac-lab -p 127.0.0.1:27018:27017 --env-file lab13/.env mongo:8.0.4
```

Без авторизации MongoDB сразу блокирует запросы:
```text
MongoServerError[Unauthorized]: Command find requires authentication
```

Файлы:
- `.env.example` - шаблон переменных окружения без паролей
- `setup.js` - загрузка 12 документов `residents`, 6 `payments`, 4 `audit_events`, создание ролей и пользователей через `passwordPrompt()`
- `tests.js` - список позитивных и негативных проверок для `viewer13`, `editor13`, `auditor13`
- `screenshots/` - скриншоты проверок (успешные запросы и `Unauthorized`, без паролей)
- `report.pdf` - отчет по работе

## Модель угроз и матрица доступа

Если выдать сотрудникам общежития встроенную роль `readWrite` на всю базу `dorm_lab13`, при компрометации учетной записи дежурного или коменданта утекут финансовые записи из `payments`. Лишнее право `remove` у редактора создает риск случайного удаления карточек проживающих вместо смены статуса на `checked_out`, а право записи в `audit_events` у аудитора позволяет подделать журнал. Поэтому права заданы точечно на конкретные коллекции и действия.

| Пользователь | Роль | `residents` (рабочая) | `payments` (защищенная) | `audit_events` (журнал) |
|---|---|---|---|---|
| `viewer13` | `dormViewer` | `find` | нет доступа | нет доступа |
| `editor13` | `dormEditor` | `find`, `insert`, `update` (без `remove`) | нет доступа | нет доступа |
| `auditor13` | `dormAuditor` | нет доступа | нет доступа | `find` |

## Создание ролей и пользователей (секреты удалены)

```js
use dorm_lab13

db.createRole({
  role: "dormViewer",
  privileges: [{ resource: { db: "dorm_lab13", collection: "residents" }, actions: ["find"] }],
  roles: []
})

db.createRole({
  role: "dormEditor",
  privileges: [{ resource: { db: "dorm_lab13", collection: "residents" }, actions: ["find", "insert", "update"] }],
  roles: []
})

db.createRole({
  role: "dormAuditor",
  privileges: [{ resource: { db: "dorm_lab13", collection: "audit_events" }, actions: ["find"] }],
  roles: []
})

db.createUser({ user: "viewer13",  pwd: passwordPrompt(), roles: [{ role: "dormViewer",  db: "dorm_lab13" }] })
db.createUser({ user: "editor13",  pwd: passwordPrompt(), roles: [{ role: "dormEditor",  db: "dorm_lab13" }] })
db.createUser({ user: "auditor13", pwd: passwordPrompt(), roles: [{ role: "dormAuditor", db: "dorm_lab13" }] })
```

Проверка `db.getRoles({ showPrivileges: true })` показала, что ни у одной роли нет прав на всю базу (`collection: ""`). Чтобы проверить исправление избыточных прав, сначала выдал `dormEditor` действие `remove`, затем отозвал его и перепроверил `deleteOne`:
```js
db.revokePrivilegesFromRole("dormEditor", [
  { resource: { db: "dorm_lab13", collection: "residents" }, actions: ["remove"] }
])
```

## Таблица проверок (14 тестов: 5 ALLOW, 9 DENY)

| № | Пользователь | Действие | Ожидалось | Фактический результат | Вывод |
|---:|---|---|---|---|---|
| 1 | `viewer13` | `db.residents.findOne({residentId: 3001})` | ALLOW | Документ `Айдар Сериков` | OK |
| 2 | `viewer13` | `db.residents.insertOne({residentId: 3099})` | DENY | `MongoServerError[Unauthorized]` | OK |
| 3 | `viewer13` | `db.payments.findOne({residentId: 3001})` | DENY | `MongoServerError[Unauthorized]` | OK |
| 4 | `viewer13` | `db.audit_events.findOne({event: "seed"})` | DENY | `MongoServerError[Unauthorized]` | OK |
| 5 | `editor13` | `db.residents.findOne({residentId: 3001})` | ALLOW | Документ `Айдар Сериков` | OK |
| 6 | `editor13` | `db.residents.insertOne({residentId: 3013, ...})` | ALLOW | `acknowledged: true` | OK |
| 7 | `editor13` | `db.residents.updateOne({residentId: 3013}, ...)` | ALLOW | `matchedCount: 1, modifiedCount: 1` | OK |
| 8 | `editor13` | `db.residents.deleteOne({residentId: 3013})` | DENY | `MongoServerError[Unauthorized]` | OK |
| 9 | `editor13` | `db.payments.findOne({residentId: 3001})` | DENY | `MongoServerError[Unauthorized]` | OK |
| 10 | `editor13` | `db.audit_events.findOne({event: "seed"})` | DENY | `MongoServerError[Unauthorized]` | OK |
| 11 | `auditor13` | `db.audit_events.findOne({event: "seed"})` | ALLOW | Запись `eventId: 1` | OK |
| 12 | `auditor13` | `db.audit_events.insertOne({event: "tamper_attempt"})` | DENY | `MongoServerError[Unauthorized]` | OK |
| 13 | `auditor13` | `db.residents.findOne({residentId: 3001})` | DENY | `MongoServerError[Unauthorized]` | OK |
| 14 | `auditor13` | `db.payments.findOne({residentId: 3001})` | DENY | `MongoServerError[Unauthorized]` | OK |

## Скриншоты проверок

![Проверки viewer13](screenshots/01_viewer13_tests.png)

![Проверки editor13](screenshots/02_editor13_tests.png)

![Проверки auditor13](screenshots/03_auditor13_tests.png)

## Контрольные вопросы

11. Аутентификация проверяет личность подключающегося (кто это), а авторизация определяет, какие операции над какими базами и коллекциями ему разрешены.
12. RBAC назначает права через роли, а принцип минимальных привилегий требует выдавать только те коллекции и действия, которые реально нужны для задачи.
13. Негативные тесты доказывают, что запрещенные операции действительно возвращают `Unauthorized` и пользователь случайно не получил лишние права.
14. `readWrite` на всю БД открывает чтение, изменение и удаление сразу во всех коллекциях, включая защищенные (`payments`) и журнал (`audit_events`).
15. Вводить пароли интерактивно (`-p`, `passwordPrompt()`), локальные секреты держать только в `.env` из `.gitignore`, в Git выкладывать `.env.example` с плейсхолдерами и не оставлять пароли в скриншотах и истории команд.
16. Пользовательская роль задается набором привилегий `(resource: {db, collection}, actions: [...])` - например `find`, `insert`, `update`, `remove`, `createIndex` для конкретной коллекции.
17. Отозвать лишние действия через `db.revokePrivilegesFromRole(...)` или перезаписать роль через `db.updateRole(...)`, затем повторно прогнать позитивные и негативные тесты.

## Вывод

В этой лабе я поднял MongoDB 8.0.4 с авторизацией в Docker и настроил ролевой доступ для варианта 3 (общежитие, база `dorm_lab13`). Роли `dormViewer`, `dormEditor` и `dormAuditor` ограничены конкретными коллекциями и минимально нужными действиями (у `dormEditor` отозвано право `remove`, а защищенная коллекция `payments` закрыта для всех трех ролей). Все 14 тестов (5 разрешенных и 9 запрещенных) совпали с матрицей доступа. Для продакшена стоит добавить TLS, отдельную роль бухгалтера только на `payments` и регулярную ротацию паролей. Подробный отчет в `report.pdf`.
