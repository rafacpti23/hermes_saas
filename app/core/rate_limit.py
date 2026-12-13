"""Rate limiter em memória por IP e por usuário para proteção contra brute-force."""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import HTTPException


class LoginRateLimiter:
    """Janela deslizante thread-safe para tentativas de login falhas."""

    def __init__(
        self,
        max_attempts: int | None = None,
        window_seconds: int | None = None,
    ) -> None:
        self.max_attempts = max_attempts or int(os.environ.get("AUTH_RATE_LIMIT_MAX_ATTEMPTS", "5"))
        self.window_seconds = window_seconds or int(os.environ.get("AUTH_RATE_LIMIT_WINDOW_SECONDS", "60"))
        self._attempts: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, bucket: Deque[float], now: float) -> None:
        cutoff = now - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    @staticmethod
    def _keys(ip: str, email: str) -> tuple[str, str]:
        clean_ip = (ip or "unknown").strip()
        clean_email = (email or "").strip().lower()
        return f"ip:{clean_ip}", f"user:{clean_email}"

    def check(self, ip: str, email: str) -> None:
        """Lança HTTP 429 se IP ou e-mail ultrapassaram o limite na janela."""
        now = time.monotonic()
        ip_key, user_key = self._keys(ip, email)
        with self._lock:
            for key in (ip_key, user_key):
                bucket = self._attempts[key]
                self._prune(bucket, now)
                if len(bucket) >= self.max_attempts:
                    retry_after = max(1, int(self.window_seconds - (now - bucket[0])))
                    raise HTTPException(
                        status_code=429,
                        detail="Muitas tentativas seguidas. Aguarde um minuto antes de tentar novamente.",
                        headers={"Retry-After": str(retry_after)},
                    )

    def record_failure(self, ip: str, email: str) -> None:
        """Registra falha de autenticação para IP e e-mail."""
        now = time.monotonic()
        ip_key, user_key = self._keys(ip, email)
        with self._lock:
            for key in (ip_key, user_key):
                bucket = self._attempts[key]
                self._prune(bucket, now)
                bucket.append(now)

    def reset(self, ip: str, email: str) -> None:
        """Limpa contador do usuário e do IP após login bem-sucedido."""
        ip_key, user_key = self._keys(ip, email)
        with self._lock:
            self._attempts.pop(user_key, None)
            self._attempts.pop(ip_key, None)
