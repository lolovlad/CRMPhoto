# Photography CRM

Клиент-серверная CRM фотостудии: FastAPI, PostgreSQL, MinIO, Redis, Celery и Nginx. Мобильный клиент на Kivy подключается только к HTTP API.

## Требования

- Docker и Docker Compose
- [uv](https://docs.astral.sh/uv/) и Python 3.11 для мобильного клиента. Интерпретатор ставит `uv`, отдельно создавать venv не нужно.
- Перед первой сборкой образа MinIO нужен бинарный файл `infrastructure/minio/minio`. Официальный образ `minio/minio` больше не публикуется. На Linux и macOS его скачивает `scripts/fetch-minio.sh`. На Windows его можно скачать так:

```powershell
curl.exe -L -o infrastructure\minio\minio https://github.com/minio/minio/releases/download/RELEASE.2025-09-07T16-13-09Z/minio.linux-amd64.RELEASE.2025-09-07T16-13-09Z
```

Контрольная сумма SHA-256: `7c5bd8512c6e966455b1d198209358b2d191c77a83ab377c4073281065fb855f`.

## Первый запуск

```bash
cp .env.example .env
docker compose up -d --build
```

При первом старте backend дожидается PostgreSQL, создаёт bucket MinIO, применяет миграции Alembic и, если `APP_ENV=development` и `SEED_DEMO_DATA=true`, заполняет демонстрационную студию. Повторный запуск не создаёт вторую организацию.

Публичная точка входа — Nginx:

- API: http://127.0.0.1:8080/api/v1/
- Swagger: http://127.0.0.1:8080/docs
- Проверка: http://127.0.0.1:8080/health

Порты PostgreSQL, Redis, MinIO и uvicorn опубликованы только на `127.0.0.1`, чтобы не пересекаться с другими локальными сервисами: PostgreSQL `5433`, Redis `6380`, MinIO API `9010`, консоль MinIO `9011`, uvicorn `8010`. С телефона в локальной сети открывайте `http://<IP-компьютера>:8080`. Консоль MinIO в интернет не публикуется.

## Состояние и логи

```bash
docker compose ps
docker compose logs -f
docker compose logs -f backend
```

## Остановка и перезапуск

```bash
docker compose down
docker compose restart
```

`docker compose down` удаляет контейнеры и сохраняет именованные тома PostgreSQL, Redis и MinIO. Полное удаление данных — отдельная операция:

```bash
docker compose down -v
```

## Демонстрационные пользователи

Пароль берётся из `DEMO_PASSWORD` в `.env` и в исходный код не записывается. В примере для разработки это `change-me-dev-only`.

| Роль | Почта |
| --- | --- |
| Руководитель | owner@demo.studio |
| Администратор | admin@demo.studio |
| Фотографы | photo1@demo.studio, photo2@demo.studio, photo3@demo.studio |
| Ретушёры | retouch1@demo.studio, retouch2@demo.studio |
| Клиенты | client1@demo.studio … client8@demo.studio |

В production (`APP_ENV=production`) демонстрационные пользователи не создаются.

## Тесты

```bash
docker compose exec backend pytest -q
```

Локально, без контейнера:

```bash
cd backend
uv sync
uv run pytest -q
```

Тесты используют базу `crm_test` и не пишут в `photography_crm`.

## Мобильное приложение

Каталог `mobile/` запускается на компьютере и ходит в API через Nginx. Адрес задаётся в `mobile/app/core/config.py`: `http://127.0.0.1:8080/api/v1` для рабочего стола. Для сборки Android этот адрес нужно заменить на IP компьютера в локальной сети или на домен production. `localhost` на телефоне указывает на сам телефон.

```bash
cd mobile
uv sync
uv run python main.py
```

`uv sync` скачивает CPython 3.11, если его ещё нет, и ставит зависимости из `uv.lock`. KivyMD берётся из `mobile/wheels`: официальный пакет при сборке на Windows не включает файлы интерфейса `.kv`.

## Документация

- [Архитектура](docs/architecture.md)
- [База данных](docs/database.md)
- [API](docs/api.md)
- [Руководство пользователя](docs/user_guide.md)
