"""Klien Gemini yang menjaga jarak antar request dan mengulang saat kuota per menit habis."""

import time

RETRY_WAIT = 40  # detik
RETRIES = 3


def _is_quota(error: Exception) -> bool:
    text = f"{type(error).__name__} {error}".lower()
    return any(word in text for word in ("429", "resource_exhausted", "ratelimit", "503", "unavailable"))


class PacedClient:
    def __init__(self, client, interval: float, sleep=time.sleep):
        self.client, self.interval, self.sleep = client, interval, sleep
        self.interactions = self
        self.last = 0.0
        self.errors: list[str] = []  # galat yang tidak pulih, agar tidak dianggap kesalahan agent
        if hasattr(client, "models"):
            self.models = client.models

    def create(self, **kwargs):
        for attempt in range(RETRIES + 1):
            self.sleep(max(0.0, self.last + self.interval - time.monotonic()))
            self.last = time.monotonic()
            try:
                return self.client.interactions.create(**kwargs)
            except Exception as e:
                if attempt == RETRIES or not _is_quota(e):
                    self.errors.append(f"{type(e).__name__}: {e}"[:300])
                    raise
                self.sleep(RETRY_WAIT)
