# API

Базовый префикс: `/api/v1`. Интерактивная схема: `/docs` (доступна, пока `DEBUG=true`).

Почти все методы требуют заголовок `Authorization: Bearer <access_token>`. Ошибки приложения возвращают JSON `detail` и код `code` без трассировки. Неизвестный или чужой объект — 404.

## Авторизация

- `POST /auth/register` — регистрация клиента в организации.
- `POST /auth/login` — вход по почте или телефону.
- `POST /auth/refresh` — новая пара токенов, старый refresh отзывается.
- `POST /auth/logout` — отзыв refresh-токена.
- `POST /auth/password` — смена пароля.
- `POST /auth/recovery` и `POST /auth/recovery/confirm` — код восстановления. В development ответ может содержать `dev_code`.
- `GET /users/me`, `PATCH /users/me`.
- `GET /users`, `POST /users/{id}/block`, `POST /users/{id}/unblock`.

## Организация и каталог

- `GET /organization`, `PATCH /organization`, `GET /organization/public/{slug}`.
- Клиенты: `/clients`, архив, восстановление, взаимодействия.
- Сотрудники: `/employees`, график, блокировка, заказы и статистика.
- Категории и услуги: `/service-categories`, `/services`, опции и изображение.
- Помещения: `/studios`, часы, блокировка, фотозоны, расписание.

## Брони и заказы

- `GET /bookings/dates`, `GET /bookings/slots`, `GET /bookings/photographers`.
- `POST /bookings/holds`, `POST /bookings/{id}/cancel`.
- `POST /orders`, `POST /orders/from-hold`, список и карточка.
- `POST /orders/{id}/transition`, `POST /orders/{id}/reschedule`, `GET /orders/{id}/balance`.

## Финансы и аналитика

- `GET /payments`, `POST /payments`, `GET /payments/orders/{order_id}`.
- `GET /expenses`, `POST /expenses`, `PATCH /expenses/{id}`.
- `GET /analytics/summary`, `/revenue-by-month`, `/services`, `/studios`, `/photographers`.
- Бонусы: `/loyalty/me`, журнал и ручная корректировка руководителя.

## Фотографии

- `POST /galleries`, публикация, загрузка `POST /galleries/{id}/photos`.
- `GET /photos/{id}/download`, `POST /photos/{id}/link`.
- `GET /storage/{token}` — скачивание по подписанной ссылке.
- Ретушь: `/retouch` и смена статуса задачи.
- Отзывы: `GET /reviews`, `POST /reviews`.
- Уведомления: `GET /notifications`, отметка прочитанным.

Проверка здоровья без авторизации: `GET /health`.
