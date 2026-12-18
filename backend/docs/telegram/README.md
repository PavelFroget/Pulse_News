# Парсинг Telegram

Проверка из корня проекта без ключей Telegram и без записи новостей:

```sh
python -m pip install -r backend/requirements.txt
python -m backend.services.parsing --url https://t.me/kod_ru --dry-run
```

Можно подставить любой публичный канал с веб-предпросмотром. Если источник «Код Дурова» уже сохранён со старым адресом, обновите `url` на `https://t.me/kod_ru`, а `telegram_channel_id` — на `kod_ru`.

Для периодического сбора зарегистрируйте активный источник с `type=telegram` и публичным `@username` в `telegram_channel_id` или ссылкой на канал в `url`. В окружении бэкенда или в `.env` рабочего каталога включите `ENABLE_SCHEDULER=true` и `ENABLE_TELEGRAM_PARSING=true` (см. [пример](../../.env.example)). Ручной запуск по зарегистрированным каналам: `python -m backend.services.parsing --telegram-only`. Ключ `--dry-run` не записывает новости и статусы удалений.

Публичный предпросмотр **не подтверждает удаление**. Для чтения через Telegram API и проверки удалений укажите `TELEGRAM_API_ID`, `TELEGRAM_API_HASH` и ранее авторизованную Telethon `StringSession` в `TELEGRAM_SESSION` (не токен бота). Храните hash и сессию как секреты. При заданной сессии API управления парсером требует права администратора. `TELEGRAM_FETCH_LIMIT` ограничивает число новых постов за запуск (по умолчанию 35).

Парсер сохраняет текст или подпись, форматирование (`entities`, смещения в UTF-16), типы медиа, `published_at` и обезличенный `forward_origin` (`type` и `forwarded`, без ID, имён и username). Документ соответствует `normalized_post_draft`: `title`, `content`, `snippet`, `image_url`, `original_url`, `published_at`, `external_message_id`, `telegram_metadata` (`entities`, `media`, `forward_origin`, `post_kind`: `text` / `caption` / `media`). Текст обрезается до `MAX_TEXT_LENGTH` (20 000 символов). Медиафайлы не скачиваются; публичные URL из предпросмотра сохраняются, когда доступны. Комментарии и ответы не собираются. Если Telegram API подтверждает отсутствие сохранённого поста по его ID, новость помечается `deleted=true` и скрывается из выдачи. Если был удалён представитель кластера, его заменяет активный вариант.

После сохранения нового поста в `news.raw_message_ref` записывается ссылка вида `telegram:<channel>/<post_id>`, а в outbox-таблицу `telegram_post_events` добавляется событие `telegram.post.created` с тем же `raw_message_ref` и payload. Повторный парсинг того же поста не создаёт дубль новости или события. При регистрации источника через парсер фиксируются `legal_consent_flag=true`, статус `active` и `access_method` (`preview` без ключей Telegram API или `mtproto` при настроенной сессии).

Ошибки и лимиты:

- `FloodWaitError`/`retry_after` не завершают источник ошибкой: в `sources.retry_after_at` записывается время следующей попытки, следующие опросы до его наступления пропускаются.
- Ошибки авторизации Telegram API учитываются в `sources.auth_error_count`; после 5 ошибок подряд источник переводится в `status=suspended` и больше не выбирается обычным запуском. Успешный опрос сбрасывает счётчик.
- Разрыв последовательности ID постов фиксируется в `pending_gap_ids` и `gap_started_at`; пропущенные ID запрашиваются через API при следующих опросах в пределах 24 часов. Если закрыть разрыв не удалось, через 24 часа фиксируется alert, разрыв закрывается, а более старые ID отсекаются через `gap_cutoff_id`.

Для ручной проверки удаления опубликуйте пост в своём тестовом канале, сохраните его через `--telegram-only`, удалите пост в Telegram и повторите запуск. Ожидаемый результат: `удалено=1`, а ранее сохранённый пост не выдаётся через `/api/news`.

Автопроверки Telegram-парсинга и публикации: `python -m pytest qa/backend/test_telegram_parsing.py`. Полный чек-лист и отчёт — в `qa/backend/[Testing + BE] Протестировать Telegram-парсинг и публикацию полученных новостей/`.
