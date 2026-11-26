# База данных

PostgreSQL 16. Схема создаётся миграцией Alembic `0001_initial`. Первичные ключи — UUID. Деньги — `NUMERIC`. Время фотосессий — `timestamptz`.

## Идентификация

- `organizations` — студии-арендаторы системы, часовой пояс и счётчик номера заказа.
- `users` — учётные записи. Почта и телефон уникальны, пароль хранится как хеш Argon2id.
- `roles`, `permissions`, `role_permissions`, `user_roles` — роли и права. Пользователь может иметь несколько ролей.
- `refresh_tokens` — хеш refresh-токена и срок действия. При обновлении старый токен отзывается.
- `password_reset_tokens` — хеш кода восстановления.
- `audit_logs` — журнал значимых действий.

## Клиенты и сотрудники

- `clients` — карточка клиента. Может существовать без пользователя приложения.
- `client_interactions` — заметки о контактах.
- `employees` — сотрудник, связанный с пользователем.
- `employee_schedules` — график по дням недели. Пустой график означает, что фотограф доступен в часы зала.

## Каталог и помещения

- `service_categories`, `services`, `service_addons`.
- `studios`, `studio_zones`, `studio_working_hours`.

## Заказы и брони

- `bookings` — интервал, статус `HOLD`, `CONFIRMED`, `CANCELLED` или `EXPIRED`.
- Ограничения `EXCLUDE USING gist` не дают двум активным броням пересечься в одном зале или у одного фотографа.
- `orders` — снимок цены, статус, ссылка на бронь.
- `order_addons` — опции на момент заказа.
- `order_history` — смена статусов.

Допустимые переходы заказа: `NEW` → подтверждение или отмена; `CONFIRMED` → `SHOOTING_COMPLETED` или отмена; далее `PROCESSING`, `READY`, `COMPLETED`. Из `READY` отмена уже невозможна.

## Финансы и лояльность

- `payments` — `PAYMENT`, `PREPAYMENT`, `REFUND` и метод `CASH` или `CASHLESS`.
- `expenses` — расходы студии.
- `loyalty_accounts` — баланс не ниже нуля.
- `loyalty_transactions` — журнал начислений, списаний и ручных корректировок.

## Медиа и отзывы

- `galleries`, `photos` — метаданные. `photos.object_key` указывает на объект MinIO.
- `retouch_tasks`, `retouch_history`.
- `reviews` — один активный отзыв клиента на заказ, оценка от 1 до 5.
- `notifications` — внутренние уведомления.

Новые изменения схемы добавляются отдельными ревизиями Alembic, а не правкой уже применённой `0001_initial`.
