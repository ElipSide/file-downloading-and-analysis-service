"""Оркестрация скачивания каталога.

Цикл на кандидата:
  1. GET /api/files/names        -> список имён (3..9), пусто = каталог скачан;
  2. POST /api/files/download    -> ZIP (не более 3 имён за запрос), извлекаем и сохраняем;
  3. POST /api/files/downloaded  -> помечаем скачанные, чтобы они ушли из выдачи имён.

Обрабатываются 429/403 (пауза по Retry-After) и 404 (файл пропал из каталога).
Выполняется в фоне через asyncio; состояние доступно снаружи через snapshot().
"""
import asyncio
import io
import zipfile
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

from . import config, storage
from .api_client import ApiClient, NotFound, RateLimited

NSK = ZoneInfo(config.NSK_TZ)


def _chunks(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def _extract_zip(data: bytes) -> list[tuple[str, str]]:
    """Достаёт из ZIP пары (имя файла, содержимое-строка)."""
    out = []
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            with zf.open(info) as fh:
                content = fh.read().decode("utf-8", errors="replace").strip()
            out.append((info.filename, content))
    return out


def _fmt_nsk(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(NSK).strftime("%Y-%m-%d %H:%M:%S")


class DownloadJob:
    def __init__(self, candidate_id: str):
        self.candidate_id = candidate_id
        self.status = "running"  # running | waiting | completed | error
        self.started_at = datetime.now(timezone.utc)
        self.finished_at: datetime | None = None
        self.message = "Запуск процесса…"
        self.error: str | None = None

        self.batches = 0          # сколько партий имён обработано
        self.batch_total = 0      # N — получено имён в текущей партии
        self.batch_done = 0       # M — скачано из текущей партии
        self.downloaded = 0       # всего скачано за этот запуск
        self.skipped = 0          # файлов пропущено (404 / пропали из каталога)

        self.wait_until: datetime | None = None  # до какого момента длится пауза

    def snapshot(self) -> dict:
        return {
            "status": self.status,
            "candidate_id": self.candidate_id,
            "started_at_utc": self.started_at.isoformat(),
            "started_at_nsk": _fmt_nsk(self.started_at),
            "finished_at_nsk": _fmt_nsk(self.finished_at),
            "message": self.message,
            "error": self.error,
            "batches": self.batches,
            "batch_total": self.batch_total,
            "batch_done": self.batch_done,
            "downloaded": self.downloaded,
            "skipped": self.skipped,
            "wait_seconds": (
                max(0, round((self.wait_until - datetime.now(timezone.utc)).total_seconds()))
                if self.wait_until and self.status == "waiting"
                else 0
            ),
        }


class JobManager:
    """Держит одну активную задачу скачивания и её состояние."""

    def __init__(self):
        self.job: DownloadJob | None = None
        self.last_candidate_id: str = config.DEFAULT_CANDIDATE_ID
        self._task: asyncio.Task | None = None

    def is_running(self) -> bool:
        return self.job is not None and self.job.status in ("running", "waiting")

    async def start(self, candidate_id: str) -> DownloadJob:
        if self.is_running():
            return self.job
        self.last_candidate_id = candidate_id
        self.job = DownloadJob(candidate_id)
        self._task = asyncio.create_task(self._run(self.job))
        return self.job

    async def _call(self, job: DownloadJob, factory, description: str):
        """Выполнить запрос к API с учётом пауз по rate limit."""
        for attempt in range(config.MAX_RETRIES):
            try:
                result = await factory()
                job.status = "running"
                job.wait_until = None
                await asyncio.sleep(config.REQUEST_DELAY)  # вежливая пауза
                return result
            except RateLimited as rl:
                job.status = "waiting"
                job.wait_until = datetime.now(timezone.utc) + timedelta(
                    seconds=rl.retry_after
                )
                kind = "блокировка" if rl.status_code == 403 else "лимит запросов"
                job.message = (
                    f"{description}: {kind} ({rl.status_code}), "
                    f"пауза {int(rl.retry_after)} с "
                    f"[попытка {attempt + 1}/{config.MAX_RETRIES}]"
                )
                await asyncio.sleep(rl.retry_after)
        raise RuntimeError(
            f"{description}: превышено число попыток из-за ограничений API"
        )

    async def _download_batch(
        self, job: DownloadJob, client: ApiClient, names: list[str]
    ) -> list[str]:
        """Скачать и сохранить одну партию имён. Возвращает реально скачанные имена."""
        stored: list[str] = []
        for chunk in _chunks(names, config.DOWNLOAD_CHUNK):
            try:
                data = await self._call(
                    job, lambda c=chunk: client.download_zip(c), "Скачивание архива"
                )
                files = _extract_zip(data)
            except NotFound:
                # Кто-то забрал файлы раньше — пробуем по одному, пропуская пропавшие.
                files = []
                for name in chunk:
                    try:
                        data = await self._call(
                            job,
                            lambda n=name: client.download_zip([n]),
                            "Скачивание файла",
                        )
                        files.extend(_extract_zip(data))
                    except NotFound:
                        job.skipped += 1

            for fname, content in files:
                is_new = storage.save_file(
                    job.candidate_id,
                    fname,
                    content,
                    datetime.now(timezone.utc).isoformat(),
                )
                stored.append(fname)
                if is_new:
                    job.downloaded += 1
                job.batch_done += 1
                job.message = (
                    f"Получено {job.batch_total} названий файлов, "
                    f"скачано {job.batch_done} из {job.batch_total}"
                )
        return stored

    async def _run(self, job: DownloadJob) -> None:
        client = ApiClient()
        try:
            while True:
                names = await self._call(
                    job,
                    lambda: client.get_names(job.candidate_id),
                    "Получение имён",
                )
                if not names:
                    job.status = "completed"
                    job.message = (
                        f"Каталог полностью скачан. Всего за запуск: {job.downloaded} файлов."
                    )
                    break

                job.batches += 1
                job.batch_total = len(names)
                job.batch_done = 0
                job.message = f"Получено {len(names)} названий файлов, скачиваю…"

                stored = await self._download_batch(job, client, names)

                if stored:
                    await self._call(
                        job,
                        lambda: client.mark_downloaded(job.candidate_id, stored),
                        "Отметка скачанных",
                    )
        except httpx.HTTPError as exc:
            job.status = "error"
            job.error = str(exc)
            job.message = f"Сетевая ошибка: {exc}"
        except Exception as exc:  # noqa: BLE001 - показываем причину пользователю
            job.status = "error"
            job.error = str(exc)
            job.message = f"Ошибка: {exc}"
        finally:
            job.wait_until = None
            job.finished_at = datetime.now(timezone.utc)
            await client.close()
