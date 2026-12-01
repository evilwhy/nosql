// Позитивные и негативные проверки RBAC для варианта 3 (Общежитие, dorm_lab13)
// Каждая группа выполняется в отдельной сессии mongosh с интерактивным вводом пароля (-p).

// === 1. Пользователь viewer13 (роль dormViewer: только чтение residents) ===
// mongosh --host 127.0.0.1 --port 27018 --authenticationDatabase dorm_lab13 -u viewer13 -p
use dorm_lab13
db.residents.findOne({ residentId: 3001 })                      // ALLOW: документ проживающего
db.residents.insertOne({ residentId: 3099, fullName: "Тест" })  // DENY:  Unauthorized
db.payments.findOne({ residentId: 3001 })                       // DENY:  Unauthorized
db.audit_events.findOne({ event: "seed" })                      // DENY:  Unauthorized

// === 2. Пользователь editor13 (роль dormEditor: find, insert, update по residents) ===
// mongosh --host 127.0.0.1 --port 27018 --authenticationDatabase dorm_lab13 -u editor13 -p
use dorm_lab13
db.residents.findOne({ residentId: 3001 })                                                   // ALLOW
db.residents.insertOne({ residentId: 3013, fullName: "Бекзат Т.", room: "405-A", block: 4 }) // ALLOW
db.residents.updateOne({ residentId: 3013 }, { $set: { room: "405-B" } })                    // ALLOW
db.residents.deleteOne({ residentId: 3013 })                                                 // DENY: Unauthorized (нет remove)
db.payments.findOne({ residentId: 3001 })                                                    // DENY: Unauthorized
db.audit_events.findOne({ event: "seed" })                                                   // DENY: Unauthorized

// === 3. Пользователь auditor13 (роль dormAuditor: только чтение audit_events) ===
// mongosh --host 127.0.0.1 --port 27018 --authenticationDatabase dorm_lab13 -u auditor13 -p
use dorm_lab13
db.audit_events.findOne({ event: "seed" })               // ALLOW
db.audit_events.insertOne({ event: "tamper_attempt" })   // DENY: Unauthorized
db.residents.findOne({ residentId: 3001 })               // DENY: Unauthorized
db.payments.findOne({ residentId: 3001 })                // DENY: Unauthorized
