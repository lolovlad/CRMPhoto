import os

# Адрес для запуска на компьютере. На Android localhost указывает на телефон,
# поэтому сборка должна задавать CRM_API_BASE с IP компьютера в сети или доменом.
DEFAULT_API_BASE = "http://127.0.0.1:8080/api/v1"


def default_api_base() -> str:
    value = os.environ.get("CRM_API_BASE", DEFAULT_API_BASE).strip().rstrip("/")
    return value


def rejects_localhost(url: str, android: bool) -> str | None:
    if android and ("localhost" in url or "127.0.0.1" in url):
        return "На телефоне укажите IP компьютера или домен. localhost там недоступен."
    return None
