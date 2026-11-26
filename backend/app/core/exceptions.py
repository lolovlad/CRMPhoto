class AppError(Exception):
    def __init__(self, detail: str, status_code: int = 400, code: str = "error"):
        self.detail = detail
        self.status_code = status_code
        self.code = code
        super().__init__(detail)


def not_found() -> AppError:
    return AppError("Не найдено", 404, "not_found")
