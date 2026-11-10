# Карта прототипа PulseNews

Стартовый экран: `Home / Desktop` (02_home_desktop.svg).  
Device: Desktop 1440×1000.  
В Figma: **Prototype → Interactions → Navigate to**.

## Переходы

| # | Откуда | Элемент | Куда | Действие в Figma |
| :-: | :--- | :--- | :--- | :--- |
| 1 | Auth | Кнопка «Войти в аккаунт» / демо-кнопка | Home | Navigate to → Home, Smart Animate 200 ms |
| 2 | Home | Заголовок или кнопка «Читать материал» в featured-карточке | News detail | Navigate to → News |
| 3 | Home | Иконка закладки в карточке | Auth (гость) / Bookmarks (авторизован) | Conditional: два прототипа или отдельный flow |
| 4 | Home | «Профиль» в шапке / пункт меню | Profile | Navigate to → Profile |
| 5 | Home | «Админка» в шапке (роль admin) | Admin | Navigate to → Admin |
| 6 | Home | Прямой переход на закрытый URL | 403 / 404 | Navigate to → States |
| 7 | News detail | «Сохранить в закладки» | Bookmarks | Navigate to → Bookmarks, overlay toast |
| 8 | Bookmarks | «Профиль» в шапке | Profile | Navigate to → Profile |
| 9 | Profile | «Выйти» / смена пароля | Auth | Navigate to → Auth, Back |

## Вторичные действия

| Экран | Действие | Результат |
| :--- | :--- | :--- |
| Home | Табы «Все / Рекомендации / Популярное / Свежее» | Смена активного таба, обновление ленты |
| Home | Фильтры и теги | Обновление выдачи, счётчик материалов |
| Home | «Показать ещё» | Догрузка следующей страницы |
| News detail | «Поделиться» | Open overlay → `13_share_modal.svg` |
| News detail | «ИИ-саммари» | Раскрытие блока / запрос квоты |
| News detail | «Первоисточник» | Внешняя ссылка |
| Bookmarks | CSV / JSON | Скачивание файла (Premium+) |
| Profile | Теги, категории, источники | Сохранение интересов |
| Admin | «Запустить парсинг» | Toast + обновление таблицы |

## Слои и состояния

- **Guest**: Home, News detail, Auth, 403/404.
- **User**: Home, News detail, Bookmarks, Profile.
- **Premium**: Bookmarks + экспорт, ИИ-квота 50/день.
- **Admin**: Home, Admin, Profile, States.

## Подсказки для Figma

1. Назовите фреймы одинаково с таблицей — так прототип проще поддерживать.
2. Для модалки «Поделиться» используйте **Open overlay** с затемнением 40–60% (фрейм `13_share_modal.svg`).
3. Для переходов назад — **Back** или **Navigate to** с сохранением истории.
4. Для табов используйте **Change to** (варианты компонента) или отдельные фреймы.
5. Проверьте прототип в **Present → Desktop** и **Present → Mobile**.