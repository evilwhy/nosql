// Лабораторная работа №15 - Вариант 3 (Учебные курсы)
// Настройка ролей минимальных привилегий и обязательных уникальных индексов.
// Запуск под администратором:
//   docker exec -it mongo-lab15 mongosh --authenticationDatabase admin -u labadmin -p
// Пароли учебных пользователей вводятся интерактивно через passwordPrompt().

use lab15_demo

// 1. Обязательные индексы уникальности
db.courses.createIndex({ courseId: 1 }, { unique: true, name: "courseId_unique" })
db.enrollments.createIndex(
  { studentId: 1, courseId: 1, semester: 1 },
  { unique: true, name: "student_course_semester_unique" }
)

// 2. Роль для приложения: чтение и запись только в рабочие коллекции lab15_demo
db.createRole({
  role: "coursesApp",
  privileges: [
    { resource: { db: "lab15_demo", collection: "courses" }, actions: ["find", "insert", "update"] },
    { resource: { db: "lab15_demo", collection: "enrollments" }, actions: ["find", "insert", "update", "remove"] }
  ],
  roles: []
})

// 3. Роль только для чтения (для проверки запрещенной записи)
db.createRole({
  role: "coursesReader",
  privileges: [
    { resource: { db: "lab15_demo", collection: "courses" }, actions: ["find"] },
    { resource: { db: "lab15_demo", collection: "enrollments" }, actions: ["find"] }
  ],
  roles: []
})

// 4. Пользователи (пароли не хранятся в коде)
db.createUser({
  user: "app_user",
  pwd: passwordPrompt(),
  roles: [{ role: "coursesApp", db: "lab15_demo" }]
})

db.createUser({
  user: "ro_user",
  pwd: passwordPrompt(),
  roles: [{ role: "coursesReader", db: "lab15_demo" }]
})

db.getRoles({ showPrivileges: true })
