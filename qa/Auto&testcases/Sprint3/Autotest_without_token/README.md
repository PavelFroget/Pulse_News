# Автотесты: Попытка доступа к закрытым ресурсам без токена

## 1. Паспорт задачи
- **Название задачи:** `[Testing] Автотесты на попытку доступа без токена`
- **Спринт:** `Sprint 3 (ZIP архивы отстой)`
- **Категория:** Безопасность API (API Security / Authentication Guard)
- **Цель:** Убедиться, что все защищенные маршруты бэкенда при попытке вызова анонимным клиентом без JWT-токена в заголовке `Authorization` гарантированно возвращают HTTP-статус **`401 Unauthorized`**, содержат заголовок **`WWW-Authenticate: Bearer`** и не раскрывают персональные данные.

---

## 2. Структура коллекции Postman
Файл коллекции:
📄 [`Autotests_Without_Token.postman_collection.json`](file:///d:/Max%20Unic/4%20курс/News_actual/qa/Auto&testcases/Sprint3/Autotest_without_token/Autotests_Without_Token.postman_collection.json)

Коллекция сгруппирована по функциональным модулям:

### Модуль 1. Аутентификация и безопасность (Auth & Security)
1. `GET /api/auth/me` — запрос профиля без токена $\rightarrow$ `401 Unauthorized`.
2. `POST /api/auth/change-password` — смена пароля без токена $\rightarrow$ `401 Unauthorized`.
3. `GET /api/auth/sessions` — просмотр сессий без токена $\rightarrow$ `401 Unauthorized`.
4. `POST /api/auth/logout` — выход из системы без токена $\rightarrow$ `401 Unauthorized`.

### Модуль 2. Закладки и Избранное (Bookmarks)
5. `GET /api/bookmarks` — запрос списка закладок без токена $\rightarrow$ `401 Unauthorized`.
6. `POST /api/bookmarks` — добавление в закладки без токена $\rightarrow$ `401 Unauthorized`.
7. `DELETE /api/bookmarks/1` — удаление из закладок без токена $\rightarrow$ `401 Unauthorized`.
8. `GET /api/bookmarks/export?format=csv` — экспорт закладок без токена $\rightarrow$ `401 Unauthorized`.

### Модуль 3. Персональные данные и История (User Data & History)
9. `GET /api/users/history` — просмотр истории чтения без токена $\rightarrow$ `401 Unauthorized`.
10. `GET /api/users/preferences` — получение настроек и любимых тегов без токена $\rightarrow$ `401 Unauthorized`.
11. `PUT /api/users/preferences` — изменение настроек пользователя без токена $\rightarrow$ `401 Unauthorized`.

### Модуль 4. Администрирование и AI-сервисы (Admin & AI Services)
12. `GET /api/admin/stats` — вызов панели администратора без токена $\rightarrow$ `401 Unauthorized`.
13. `POST /api/news/1/summary` — запуск ИИ-саммаризации статьи без токена $\rightarrow$ `401 Unauthorized`.

---

## 3. Критерии приёмки и проверочные ассерты (Assertions)
Для каждого запроса в коллекции автоматически проверяются 4 условия:
```javascript
// 1. Проверка статус-кода
pm.test("Status code is 401 Unauthorized", function () {
    pm.response.to.have.status(401);
});

// 2. Наличие заголовка WWW-Authenticate
pm.test("WWW-Authenticate header contains Bearer", function () {
    var header = pm.response.headers.get("WWW-Authenticate");
    pm.expect(header).to.include("Bearer");
});

// 3. Наличие информативного сообщения об ошибке
pm.test("Error detail message is returned", function () {
    var json = pm.response.json();
    pm.expect(json).to.have.property("detail");
    pm.expect(json.detail).to.be.a("string");
});

// 4. Отсутствие утечки приватных данных
pm.test("Private user data is not leaked in response", function () {
    var json = pm.response.json();
    pm.expect(json).to.not.have.property("email");
    pm.expect(json).to.not.have.property("items");
    pm.expect(json).to.not.have.property("password");
});
```

---

## 4. Раздел Docs
У каждого запроса в Postman в разделе **Docs** полностью расписаны:
* **Название**
* **Предусловия**
* **Степень важности**
* **Шаги для выполнения**
* **Ожидаемый результат**
* **Фактический результат**

---

## 5. Инструкция по запуску
1. Откройте **Postman**.
2. Нажмите **Import** (`Ctrl + O`).
3. Выберите файл `qa/Auto&testcases/Sprint3/Autotest_without_token/Autotests_Without_Token.postman_collection.json`.
4. Убедитесь, что сервер запущен (`http://127.0.0.1:8000`).
5. Нажмите правой кнопкой на коллекцию $\rightarrow$ **Run collection** $\rightarrow$ **Run**.
6. Все 13 тестов пройдут со статусом **PASS** (100% зелёных проверок).
