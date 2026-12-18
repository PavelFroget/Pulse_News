"""Brute-force and rate-limiting protection for authentication endpoints."""
import ipaddress
import logging
import math
import threading
import time
from typing import Dict, List, Optional, Tuple

try:
    from fastapi import HTTPException, Request, status
except ImportError:
    class HTTPException(Exception):
        def __init__(self, status_code: int, detail: str = "", headers: dict = None):
            self.status_code = status_code
            self.detail = detail
            self.headers = headers or {}
            super().__init__(detail)

    class Request:  # type: ignore
        pass

    class status:  # type: ignore
        HTTP_429_TOO_MANY_REQUESTS = 429

try:
    from backend.app.config import settings
except ImportError:
    class _FallbackSettings:
        AUTH_RATE_LIMIT_ENABLED: bool = True
        AUTH_MAX_FAILED_ATTEMPTS: int = 5
        AUTH_LOCKOUT_SECONDS: int = 300
        AUTH_ATTEMPT_WINDOW_SECONDS: int = 300
        TRUSTED_PROXIES: str = "127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"
        ML_RATE_LIMIT_ENABLED: bool = True
        ML_RATE_LIMIT_PER_MINUTE: int = 60
        ML_RATE_LIMIT_WINDOW_SECONDS: int = 60

    settings = _FallbackSettings()

DEFAULT_TRUSTED_PROXIES = "127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"

logger = logging.getLogger("pulsenews.security.ratelimit")


class LoginRateLimiter:
    """Thread-safe rate limiter tracking failed authentication attempts by IP and email."""

    def __init__(
        self,
        max_failed_attempts: Optional[int] = None,
        lockout_seconds: Optional[int] = None,
        window_seconds: Optional[int] = None,
        enabled: Optional[bool] = None,
    ):
        self._lock = threading.Lock()
        self._attempts: Dict[str, List[float]] = {}
        self._lockouts: Dict[str, float] = {}
        self._max_failed_attempts = max_failed_attempts
        self._lockout_seconds = lockout_seconds
        self._window_seconds = window_seconds
        self._enabled = enabled

    @property
    def max_failed_attempts(self) -> int:
        return self._max_failed_attempts if self._max_failed_attempts is not None else settings.AUTH_MAX_FAILED_ATTEMPTS

    @property
    def lockout_seconds(self) -> int:
        return self._lockout_seconds if self._lockout_seconds is not None else settings.AUTH_LOCKOUT_SECONDS

    @property
    def window_seconds(self) -> int:
        return self._window_seconds if self._window_seconds is not None else settings.AUTH_ATTEMPT_WINDOW_SECONDS

    @property
    def enabled(self) -> bool:
        return self._enabled if self._enabled is not None else settings.AUTH_RATE_LIMIT_ENABLED

    @staticmethod
    def _parse_ip(value: Optional[str]):
        if not value:
            return None
        candidate = value.strip()
        if candidate.startswith("[") and candidate.endswith("]"):
            candidate = candidate[1:-1]
        try:
            return ipaddress.ip_address(candidate)
        except ValueError:
            return None

    def _is_trusted_proxy(self, host: Optional[str]) -> bool:
        ip = self._parse_ip(host)
        if ip is None:
            return False
        raw_networks = getattr(settings, "TRUSTED_PROXIES", DEFAULT_TRUSTED_PROXIES) or ""
        for item in raw_networks.split(","):
            item = item.strip()
            if not item:
                continue
            try:
                network = ipaddress.ip_network(item, strict=False)
            except ValueError:
                continue
            if ip in network:
                return True
        return False

    def get_client_ip(self, request: Request) -> str:
        """Extracts client IP, trusting proxy headers only from configured proxies."""
        direct_host = None
        if request.client and request.client.host:
            direct_host = request.client.host.strip()

        if direct_host and self._is_trusted_proxy(direct_host):
            forwarded_for = request.headers.get("x-forwarded-for")
            if forwarded_for:
                # First IP in list is the original client
                first = forwarded_for.split(",")[0].strip()
                if self._parse_ip(first) is not None:
                    return first
            real_ip = request.headers.get("x-real-ip")
            if real_ip:
                candidate = real_ip.strip()
                if self._parse_ip(candidate) is not None:
                    return candidate

        if direct_host:
            return direct_host
        return "127.0.0.1"

    _get_client_ip = get_client_ip

    def _prune_expired(self, now: float) -> None:
        """Removes expired lockouts and stale attempt keys (caller holds self._lock)."""
        for key in [k for k, until in self._lockouts.items() if until <= now]:
            self._lockouts.pop(key, None)
        window = self.window_seconds
        for key in list(self._attempts):
            attempts = [t for t in self._attempts.get(key, []) if now - t <= window]
            if attempts:
                self._attempts[key] = attempts
            else:
                self._attempts.pop(key, None)

    def _is_blocked(self, key: str, now: float) -> Tuple[bool, int]:
        """Checks if a key is currently locked out."""
        lockout_until = self._lockouts.get(key)
        if lockout_until:
            if now < lockout_until:
                return True, max(1, math.ceil(lockout_until - now))
            # Lockout expired
            del self._lockouts[key]
            self._attempts.pop(key, None)
        return False, 0

    def check_rate_limit(self, request: Request, email: Optional[str] = None) -> None:
        """Checks whether the client IP or target email is locked out."""
        if not self.enabled:
            return

        now = time.time()
        ip = self.get_client_ip(request)
        ip_key = f"ip:{ip}"

        with self._lock:
            blocked, retry_after = self._is_blocked(ip_key, now)
            if blocked:
                logger.warning("Blocked login attempt from locked-out IP %s (retry in %ds)", ip, retry_after)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Слишком много неудачных попыток входа. Попробуйте снова через {retry_after} сек.",
                    headers={"Retry-After": str(retry_after)},
                )

            if email:
                email_key = f"email:{email.lower().strip()}"
                blocked, retry_after = self._is_blocked(email_key, now)
                if blocked:
                    logger.warning("Blocked login attempt for locked-out account %s (retry in %ds)", email, retry_after)
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail=f"Слишком много неудачных попыток входа для этого аккаунта. Попробуйте снова через {retry_after} сек.",
                        headers={"Retry-After": str(retry_after)},
                    )

    def record_failure(self, request: Request, email: Optional[str] = None) -> None:
        """Records a failed authentication attempt against both IP and email."""
        if not self.enabled:
            return

        now = time.time()
        ip = self.get_client_ip(request)
        keys = [f"ip:{ip}"]
        if email:
            keys.append(f"email:{email.lower().strip()}")

        window = self.window_seconds
        max_attempts = self.max_failed_attempts
        lockout_duration = self.lockout_seconds

        with self._lock:
            self._prune_expired(now)
            for key in keys:
                attempts = self._attempts.get(key, [])
                # Filter out expired attempts
                attempts = [t for t in attempts if now - t <= window]
                attempts.append(now)
                self._attempts[key] = attempts

                if len(attempts) >= max_attempts:
                    lockout_until = now + lockout_duration
                    self._lockouts[key] = lockout_until
                    self._attempts.pop(key, None)
                    logger.warning(
                        "Brute-force protection: %s reached %d failed attempts. Locked out for %d seconds.",
                        key,
                        len(attempts),
                        lockout_duration,
                    )

    def record_success(self, request: Request, email: Optional[str] = None) -> None:
        """Clears failed attempt history upon successful authentication."""
        ip = self.get_client_ip(request)
        keys = [f"ip:{ip}"]
        if email:
            keys.append(f"email:{email.lower().strip()}")

        with self._lock:
            for key in keys:
                self._attempts.pop(key, None)
                self._lockouts.pop(key, None)

    def get_status(self, request: Request, email: Optional[str] = None) -> dict:
        """Returns rate-limit status for the caller and optional email."""
        now = time.time()
        ip = self.get_client_ip(request)
        keys = [f"ip:{ip}"]
        if email:
            keys.append(f"email:{email.lower().strip()}")

        with self._lock:
            max_used = 0
            is_locked = False
            max_retry_after = 0
            for key in keys:
                blocked, retry_after = self._is_blocked(key, now)
                if blocked:
                    is_locked = True
                    max_retry_after = max(max_retry_after, retry_after)
                attempts = [t for t in self._attempts.get(key, []) if now - t <= self.window_seconds]
                max_used = max(max_used, len(attempts))

            remaining = max(0, self.max_failed_attempts - max_used) if not is_locked else 0
            return {
                "is_locked": is_locked,
                "retry_after": max_retry_after,
                "attempts_used": max_used,
                "remaining_attempts": remaining,
                "max_attempts": self.max_failed_attempts,
            }

    def reset(self) -> None:
        """Resets all rate limiter counters (useful for unit tests)."""
        with self._lock:
            self._attempts.clear()
            self._lockouts.clear()

    def get_stats(self) -> dict:
        """Returns statistics on active lockouts and tracked items."""
        with self._lock:
            now = time.time()
            self._prune_expired(now)
            return {
                "active_lockouts_count": len(self._lockouts),
                "tracked_keys_count": len(self._attempts),
                "enabled": getattr(settings, "AUTH_RATE_LIMIT_ENABLED", True),
                "max_attempts": getattr(settings, "AUTH_MAX_FAILED_ATTEMPTS", 5),
                "lockout_seconds": getattr(settings, "AUTH_LOCKOUT_SECONDS", 300),
            }


class MLRateLimiter:
    """Thread-safe sliding-window rate limiter keyed by authenticated user."""

    def __init__(
        self,
        max_requests: Optional[int] = None,
        window_seconds: Optional[int] = None,
        enabled: Optional[bool] = None,
    ):
        self._lock = threading.Lock()
        self._requests: Dict[str, List[float]] = {}
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._enabled = enabled

    @property
    def max_requests(self) -> int:
        value = self._max_requests if self._max_requests is not None else getattr(settings, "ML_RATE_LIMIT_PER_MINUTE", 60)
        return max(1, int(value))

    @property
    def window_seconds(self) -> int:
        value = (
            self._window_seconds
            if self._window_seconds is not None
            else getattr(settings, "ML_RATE_LIMIT_WINDOW_SECONDS", 60)
        )
        return max(1, int(value))

    @property
    def enabled(self) -> bool:
        return self._enabled if self._enabled is not None else getattr(settings, "ML_RATE_LIMIT_ENABLED", True)

    def consume(self, key: str) -> Tuple[int, int]:
        """Consumes one request for ``key`` or raises HTTP 429 with retry headers."""
        if not self.enabled:
            return 0, 0

        now = time.time()
        window = self.window_seconds
        limit = self.max_requests
        with self._lock:
            timestamps = [t for t in self._requests.get(key, []) if now - t < window]
            if len(timestamps) >= limit:
                retry_after = max(1, math.ceil(window - (now - timestamps[0])))
                self._requests[key] = timestamps
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Превышен лимит запросов к ML-сервису ({limit} в минуту). Повторите через {retry_after} сек.",
                    headers={
                        "Retry-After": str(retry_after),
                        "X-RateLimit-Limit": str(limit),
                        "X-RateLimit-Remaining": "0",
                    },
                )
            timestamps.append(now)
            self._requests[key] = timestamps
            if len(self._requests) > 2048:
                for stale_key in [k for k, items in self._requests.items() if not any(now - t < window for t in items)]:
                    self._requests.pop(stale_key, None)
            return limit, max(0, limit - len(timestamps))

    def reset(self) -> None:
        """Resets all counters (useful for unit tests)."""
        with self._lock:
            self._requests.clear()


login_rate_limiter = LoginRateLimiter()
ml_rate_limiter = MLRateLimiter()
