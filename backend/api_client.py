"""Асинхронный клиент к внешнему API каталога файлов.

Инкапсулирует все три ручки и превращает ответы 429/403 в исключение
``RateLimited`` с временем ожидания из заголовка ``Retry-After``.
"""
import httpx

from . import config


class RateLimited(Exception):
    """Сервер ответил 429/403 — нужно подождать retry_after секунд."""

    def __init__(self, retry_after: float, status_code: int, detail: str = ""):
        super().__init__(f"rate limited ({status_code}), retry after {retry_after}s")
        self.retry_after = retry_after
        self.status_code = status_code
        self.detail = detail


class NotFound(Exception):
    """Часть запрошенных файлов отсутствует в каталоге (404)."""


def _parse_retry_after(resp: httpx.Response) -> float:
    raw = resp.headers.get("Retry-After")
    if raw:
        try:
            wait = float(raw)
            return max(0.0, min(wait, config.MAX_RETRY_AFTER))
        except ValueError:
            pass
    return config.DEFAULT_RETRY_AFTER


class ApiClient:
    def __init__(self, base_url: str | None = None):
        self._client = httpx.AsyncClient(
            base_url=base_url or config.API_BASE_URL,
            timeout=config.HTTP_TIMEOUT,
        )

    async def close(self) -> None:
        await self._client.aclose()

    @staticmethod
    def _cid_headers(candidate_id: str | None) -> dict:
        return {"X-Candidate-Id": candidate_id} if candidate_id else {}

    async def _raw(self, method: str, path: str, **kwargs) -> httpx.Response:
        resp = await self._client.request(method, path, **kwargs)
        if resp.status_code in (429, 403):
            detail = ""
            try:
                detail = resp.json().get("detail", "")
            except Exception:
                pass
            raise RateLimited(_parse_retry_after(resp), resp.status_code, detail)
        return resp

    async def get_names(self, candidate_id: str | None) -> list[str]:
        resp = await self._raw(
            "GET", "/api/files/names", headers=self._cid_headers(candidate_id)
        )
        resp.raise_for_status()
        return resp.json()["file_names"]

    async def download_zip(self, file_names: list[str]) -> bytes:
        resp = await self._raw(
            "POST", "/api/files/download", json={"file_names": file_names}
        )
        if resp.status_code == 404:
            raise NotFound(", ".join(file_names))
        resp.raise_for_status()
        return resp.content

    async def mark_downloaded(
        self, candidate_id: str | None, file_names: list[str]
    ) -> dict:
        resp = await self._raw(
            "POST",
            "/api/files/downloaded",
            headers=self._cid_headers(candidate_id),
            json={"file_names": file_names},
        )
        resp.raise_for_status()
        return resp.json()
