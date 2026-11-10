# API-спецификация PulseNews

Базовый URL: `http://localhost:8000/api`  
Swagger UI: `http://localhost:8000/api/docs`  
Формат: JSON, кодировка UTF-8. Авторизация: `Authorization: Bearer <access_token>`.

---

## 1. Служебные

| Метод | Путь | Доступ | Описание |
| :--- | :--- | :--- | :--- |
| GET | `/api/health` | публичный | Статус, версия, количество сущностей |
| GET | `/` | публичный | Информация о сервисе и ссылки на docs |

Пример `/api/health`:

```json
{
  "status": "ok",
  "version": "1.0.0",
  "news": 120,
  "sources": 8,
  "users": 4,
  "categories": 7,
  "tags": 24
}
```

---

## 2. Аутентификация (`/api/auth`)

| Метод | Путь | Доступ | Описание |
| :--- | :--- | :--- | :--- |
| POST | `/register` | публичный | Регистрация, возвращает токены и профиль |
| POST | `/login` | публичный | Вход по email/паролю |
| POST | `/refresh` | публичный (refresh token) | Новый access-токен |
| POST | `/logout?all_devices=false` | авторизованный | Отзыв текущей или всех сессий |
| GET | `/me` | авторизованный | Текущий профиль |
| POST | `/change-password` | авторизованный | Смена пароля, отзыв всех сессий |
| GET | `/sessions` | авторизованный | Активные сессии |
| DELETE | `/sessions/{id}` | авторизованный | Отозвать сессию |
| POST | `/password-reset/request` | публичный | Запрос сброса; в DEMO_MODE возвращает `reset_token` |
| POST | `/password-reset/confirm` | публичный | Установка нового пароля по токену |

### Регистрация

```http
POST /api/auth/register
Content-Type: application/json

{
  "email": "newuser@example.com",
  "password": "Secure123!",
  "consent": true
}
```

Ответ `201`:

```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "refresh_token": "eyJ...",
  "user": {
    "id": 5,
    "email": "newuser@example.com",
    "role_id": 2,
    "role": {"id": 2, "name": "user", "description": "..."},
    "status": "active",
    "created_at": "2026-10-26T16:00:00"
  }
}
```

Ошибки: `400` — email занят или нет согласия; `422` — слабый пароль/некорректный email.

### Вход

```http
POST /api/auth/login
{"email": "user@pulsenews.local", "password": "Demo123!"}
```

`200` — токены и профиль; `401` — неверный email/пароль; `403` — аккаунт заблокирован.

### Сброс пароля (демо)

```http
POST /api/auth/password-reset/request
{"email": "user@pulsenews.local"}
```

В `DEMO_MODE=true`:

```json
{
  "message": "Если аккаунт существует, ссылка для восстановления будет отправлена.",
  "reset_token": "F8s...",
  "expires_in_minutes": 15
}
```

```http
POST /api/auth/password-reset/confirm
{"token": "F8s...", "new_password": "NewPass123!"}
```

---

## 3. Новости (`/api/news`)

| Метод | Путь | Доступ | Описание |
| :--- | :--- | :--- | :--- |
| GET | `/news` | публичный | Лента с фильтрами и пагинацией |
| GET | `/news/{id}` | публичный | Карточка новости, инкремент просмотров |
| GET | `/news/{id}/similar` | публичный | Похожие материалы / сюжет |
| POST | `/news/{id}/summary` | авторизованный | ИИ-саммари с дневной квотой |
| GET | `/news/{id}/share` | публичный | Ссылки для соцсетей |

### Параметры ленты

| Параметр | Тип | По умолчанию | Описание |
| :--- | :--- | :--- | :--- |
| `page` | int | 1 | Номер страницы |
| `limit` | int | 12 | Размер страницы, максимум 50 |
| `query` | string | — | Поиск по заголовку, тексту, сниппету |
| `category_id` | int | — | Категория |
| `tag_id` | int | — | Тег |
| `region_id` | int | — | Регион |
| `language_code` | string | — | `ru`, `en`, `zh` |
| `source_id` | int | — | Источник |
| `date_from` / `date_to` | ISO datetime | — | Диапазон публикации |
| `sort_by` | enum | `recent` | `recent`, `popular`, `recommendations` |

Ответ:

```json
{
  "items": [
    {
      "id": 1,
      "title": "Российские разработчики представили открытую платформу...",
      "snippet": "Отраслевые эксперты отмечают...",
      "content": "Полный текст...",
      "original_url": "https://pulsenews.example/news/1",
      "published_at": "2026-10-26T16:00:00",
      "created_at": "2026-10-26T16:00:01",
      "views_count": 128,
      "clickbait_score": 0.0,
      "is_explicit": false,
      "language_code": "ru",
      "cluster_id": null,
      "canonical_news_id": null,
      "content_status": "active",
      "source": {"id": 6, "name": "Код Дурова", "type": "telegram", ...},
      "category": {"id": 1, "name": "Технологии", "slug": "technology"},
      "region": {"id": 4, "name": "Европа", "code": "eu"},
      "tags": [{"id": 1, "name": "ИИ", "slug": "ai", "is_system": true}],
      "is_bookmarked": false
    }
  ],
  "total": 111,
  "page": 1,
  "limit": 12,
  "total_pages": 10,
  "next_cursor": 2
}
```

### ИИ-саммари

```http
POST /api/news/1/summary
Authorization: Bearer <token>
```

`200`:

```json
{
  "news_id": 1,
  "title": "...",
  "summary": "Краткая выжимка...",
  "key_points": ["Первый факт", "Второй факт", "Третий факт"],
  "model_version": "heuristic-mvp-1.0",
  "quota_left": 4
}
```

Ошибки: `401` — гость; `429` — квота исчерпана (5/день для user, 50/день для premium/admin).

### Шаринг

```json
{
  "news_id": 1,
  "title": "...",
  "url": "http://localhost:5173/news/1",
  "telegram_url": "https://t.me/share/url?url=...",
  "vk_url": "https://vk.com/share.php?url=...",
  "whatsapp_url": "https://api.whatsapp.com/send?text=...",
  "twitter_url": "https://twitter.com/intent/tweet?url=..."
}
```

---

## 4. Справочники

Для `regions`, `languages`, `categories`, `tags` набор операций одинаковый.

| Метод | Путь | Доступ | Описание |
| :--- | :--- | :--- | :--- |
| GET | `/api/{catalog}` | публичный | Список |
| GET | `/api/{catalog}/{id}` | публичный | Одна запись |
| POST | `/api/{catalog}` | admin | Создание |
| PUT | `/api/{catalog}/{id}` | admin | Обновление |
| DELETE | `/api/{catalog}/{id}` | admin | Удаление (409, если используется) |

Пример создания региона:

```http
POST /api/regions
Authorization: Bearer <admin_token>

{"name": "Тестовый регион", "code": "test-region", "description": "Описание"}
```

---

## 5. Источники (`/api/sources`)

| Метод | Путь | Доступ | Описание |
| :--- | :--- | :--- | :--- |
| GET | `/sources` | публичный | Список источников |
| GET | `/sources/{id}` | публичный | Один источник |
| POST | `/sources` | admin | Создание |
| PUT | `/sources/{id}` | admin | Обновление (статус, частота и т.д.) |
| DELETE | `/sources/{id}` | admin | Удаление (409, если есть новости) |
| POST | `/sources/{id}/parse` | admin | Ручной запуск парсинга |

```http
POST /api/sources
Authorization: Bearer <admin_token>

{
  "type": "web",
  "url": "https://example.com/rss",
  "name": "Example",
  "parse_frequency": 60,
  "status": "active",
  "legal_consent_flag": true,
  "geo_scope": "Россия",
  "source_quality_score": 0.8
}
```

---

## 6. Закладки (`/api/bookmarks`)

| Метод | Путь | Доступ | Описание |
| :--- | :--- | :--- | :--- |
| GET | `/bookmarks` | авторизованный | Список закладок |
| POST | `/bookmarks` | авторизованный | Добавить `{"news_id": 1}` |
| DELETE | `/bookmarks/{news_id}` | авторизованный | Удалить |
| GET | `/bookmarks/export?format=csv|json` | premium/admin | Экспорт до 1000 записей |

Ошибки: `401` — гость; `403` — экспорт на неподходящем тарифе; `409` — лимит 1000 закладок.

---

## 7. Профиль (`/api/users`)

| Метод | Путь | Доступ | Описание |
| :--- | :--- | :--- | :--- |
| GET | `/users/preferences` | авторизованный | Интересы и скрытые источники |
| PUT | `/users/preferences` | авторизованный | Обновление интересов |
| GET | `/users/history?limit=50` | авторизованный | История просмотров |
| GET | `/users/saved-filters` | авторизованный | Сохранённые фильтры |
| POST | `/users/saved-filters` | авторизованный | Создать фильтр |
| DELETE | `/users/saved-filters/{id}` | авторизованный | Удалить фильтр |

```http
PUT /api/users/preferences
Authorization: Bearer <token>

{
  "favorite_tags": [1, 2, 4],
  "favorite_categories": [1],
  "muted_sources": [3],
  "sensitive_categories_opt_in": false
}
```

---

## 8. Администрирование (`/api/admin`)

| Метод | Путь | Доступ | Описание |
| :--- | :--- | :--- | :--- |
| GET | `/admin/stats` | admin | Сводная статистика |
| GET | `/admin/users` | admin | Пользователи |
| PUT | `/admin/users/{id}` | admin | Роль/статус/компания |
| POST | `/admin/parse` | admin | Запуск парсинга всех активных источников |
| GET | `/admin/sources/health` | admin | Состояние парсеров |

Пример статистики:

```json
{
  "news_total": 120,
  "news_published_today": 1,
  "sources_total": 8,
  "sources_active": 8,
  "users_total": 4,
  "categories_total": 7,
  "tags_total": 24,
  "bookmarks_total": 14,
  "views_total": 380586,
  "last_parse_at": "2026-10-26T16:20:00"
}
```

---

## 9. ML (`/api/ml`)

| Метод | Путь | Доступ | Описание |
| :--- | :--- | :--- | :--- |
| POST | `/ml/analyze` | публичный | Определить язык, регион, категорию, теги, кликбейт |
| POST | `/ml/summary` | публичный | Извлечь саммари из переданного текста |

```http
POST /api/ml/analyze
{"title": "Нейросеть установила рекорд", "content": "Искусственный интеллект ..."}
```

```json
{
  "language": "ru",
  "region": "Россия",
  "category": "Технологии",
  "tags": ["ИИ", "Нейросети"],
  "clickbait_score": 0.0,
  "is_explicit": false,
  "estimated_read_time_min": 2,
  "published_at": "2026-10-26T16:30:00"
}
```

---

## 11. Коды ошибок

| Код | Значение |
| :--- | :--- |
| 200/201/204 | Успех |
| 400 | Некорректный запрос, дубликат, нарушение бизнес-правила |
| 401 | Нет токена / токен недействителен / сессия отозвана |
| 403 | Недостаточно прав (RBAC) |
| 404 | Сущность не найдена |
| 409 | Конфликт (лимит, используемая сущность) |
| 422 | Ошибка валидации Pydantic |
| 429 | Превышена квота ИИ-саммари |
| 500 | Внутренняя ошибка |