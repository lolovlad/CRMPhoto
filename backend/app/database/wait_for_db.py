import logging
import time

from sqlalchemy import text

from app.database.session import engine

logger = logging.getLogger(__name__)


def main() -> None:
    last_error: Exception | None = None
    for attempt in range(1, 31):
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            logger.info("PostgreSQL доступен")
            return
        except Exception as exc:
            last_error = exc
            logger.warning("Ожидание PostgreSQL, попытка %s/30", attempt)
            time.sleep(2)
    raise SystemExit(f"PostgreSQL недоступен: {last_error.__class__.__name__}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
