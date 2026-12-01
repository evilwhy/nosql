// Лабораторная работа №13 - Вариант 3 (Общежитие)
// Выполнять из административной сессии mongosh:
//   mongosh --host 127.0.0.1 --port 27018 --authenticationDatabase admin -u labadmin -p
// Пароли пользователей вводятся интерактивно через passwordPrompt().

use dorm_lab13

// 1. Синтетические данные (вымышленные, без реальных персональных данных)
db.residents.deleteMany({})
db.payments.deleteMany({})
db.audit_events.deleteMany({})

db.residents.insertMany([
  { residentId: 3001, fullName: "Айдар Сериков", room: "201-A", block: 2, faculty: "ФИТ", status: "active" },
  { residentId: 3002, fullName: "Дана Нурланова", room: "201-B", block: 2, faculty: "ФИТ", status: "active" },
  { residentId: 3003, fullName: "Тимур Алимов", room: "204-A", block: 2, faculty: "ФЭБ", status: "active" },
  { residentId: 3004, fullName: "Алина Касимова", room: "205-A", block: 2, faculty: "ФИТ", status: "active" },
  { residentId: 3005, fullName: "Ерлан Болатов", room: "301-A", block: 3, faculty: "ФПП", status: "active" },
  { residentId: 3006, fullName: "Мадина Оспанова", room: "302-B", block: 3, faculty: "ФДиТ", status: "active" },
  { residentId: 3007, fullName: "Санжар Муратов", room: "305-A", block: 3, faculty: "ФИТ", status: "active" },
  { residentId: 3008, fullName: "Аружан Кайратова", room: "306-B", block: 3, faculty: "ФЭБ", status: "active" },
  { residentId: 3009, fullName: "Нурсултан Исаев", room: "401-A", block: 4, faculty: "ФИТ", status: "active" },
  { residentId: 3010, fullName: "Камила Жумабаева", room: "402-B", block: 4, faculty: "ФДиТ", status: "active" },
  { residentId: 3011, fullName: "Дамир Сулейменов", room: "403-A", block: 4, faculty: "ФПП", status: "active" },
  { residentId: 3012, fullName: "Жансая Бекова", room: "404-B", block: 4, faculty: "ФИТ", status: "checked_out" }
])

// Защищенная коллекция оплат (недоступна для viewer13, editor13 и auditor13)
db.payments.insertMany([
  { paymentId: 9001, residentId: 3001, period: "2026-09", amountKzt: 25000, paid: true },
  { paymentId: 9002, residentId: 3002, period: "2026-09", amountKzt: 25000, paid: true },
  { paymentId: 9003, residentId: 3003, period: "2026-09", amountKzt: 25000, paid: false },
  { paymentId: 9004, residentId: 3004, period: "2026-09", amountKzt: 25000, paid: true },
  { paymentId: 9005, residentId: 3005, period: "2026-09", amountKzt: 25000, paid: true },
  { paymentId: 9006, residentId: 3006, period: "2026-09", amountKzt: 25000, paid: false }
])

// Отдельный журнал аудита (только чтение для auditor13)
db.audit_events.insertMany([
  { eventId: 1, event: "seed", actor: "labadmin", target: "residents", at: ISODate("2026-11-30T09:00:00Z") },
  { eventId: 2, event: "checkin", actor: "editor13", target: "resident:3001", at: ISODate("2026-11-30T09:15:00Z") },
  { eventId: 3, event: "room_change", actor: "editor13", target: "resident:3005", at: ISODate("2026-11-30T10:20:00Z") },
  { eventId: 4, event: "checkout", actor: "editor13", target: "resident:3012", at: ISODate("2026-11-30T11:05:00Z") }
])

// 2. Пользовательские роли с минимальными привилегиями по конкретным коллекциям
db.createRole({
  role: "dormViewer",
  privileges: [
    { resource: { db: "dorm_lab13", collection: "residents" }, actions: ["find"] }
  ],
  roles: []
})

db.createRole({
  role: "dormEditor",
  privileges: [
    { resource: { db: "dorm_lab13", collection: "residents" }, actions: ["find", "insert", "update"] }
  ],
  roles: []
})

db.createRole({
  role: "dormAuditor",
  privileges: [
    { resource: { db: "dorm_lab13", collection: "audit_events" }, actions: ["find"] }
  ],
  roles: []
})

// 3. Создание пользователей (пароли задаются интерактивно, в файл не сохраняются)
db.createUser({
  user: "viewer13",
  pwd: passwordPrompt(),
  roles: [{ role: "dormViewer", db: "dorm_lab13" }]
})

db.createUser({
  user: "editor13",
  pwd: passwordPrompt(),
  roles: [{ role: "dormEditor", db: "dorm_lab13" }]
})

db.createUser({
  user: "auditor13",
  pwd: passwordPrompt(),
  roles: [{ role: "dormAuditor", db: "dorm_lab13" }]
})

// Проверка ролей и привилегий (убеждаемся, что нет прав на всю БД collection: "")
db.getRoles({ showPrivileges: true })

// Пример исправления избыточной роли (если у dormEditor случайно было действие remove):
// db.revokePrivilegesFromRole("dormEditor", [
//   { resource: { db: "dorm_lab13", collection: "residents" }, actions: ["remove"] }
// ])
