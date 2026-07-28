"""Конфигурация сервиса. Значения можно переопределить через переменные окружения."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "files.db"

# Внешнее API, которое раздаёт каталог файлов.
API_BASE_URL = os.getenv("API_BASE_URL", "http://91.199.149.128:18001")

# Идентификатор кандидата (заголовок X-Candidate-Id). Если пусто — API опознаёт по IP.
DEFAULT_CANDIDATE_ID = os.getenv("CANDIDATE_ID", "candidate-demo")

# Максимум файлов за один запрос POST /api/files/download (ограничение API).
DOWNLOAD_CHUNK = 3

# Вежливая пауза между запросами к API, чтобы не ловить 429.
REQUEST_DELAY = float(os.getenv("REQUEST_DELAY", "0.4"))

# Ретраи при попадании в rate limit (429 / 403).
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "8"))
# Пауза по умолчанию, если сервер не прислал заголовок Retry-After.
DEFAULT_RETRY_AFTER = float(os.getenv("DEFAULT_RETRY_AFTER", "5"))
# Верхняя граница ожидания на одну паузу (защита от абсурдных значений).
MAX_RETRY_AFTER = float(os.getenv("MAX_RETRY_AFTER", "1900"))

# Таймзона Новосибирска для отображения времени.
NSK_TZ = "Asia/Novosibirsk"

HTTP_TIMEOUT = float(os.getenv("HTTP_TIMEOUT", "30"))
