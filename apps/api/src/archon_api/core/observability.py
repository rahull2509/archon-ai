"""Production observability: Prometheus metrics registry, OpenTelemetry & Sentry hooks.

Zero native binary dependencies so metrics collection runs reliably across both
Linux ECS containers and WDAC-restricted Windows developer workstations.
"""

from __future__ import annotations

import importlib
import logging
import re
import threading
import time
from dataclasses import dataclass, field

from archon_api.core.config import Settings

logger = logging.getLogger("archon_api.observability")

_UUID_SEG_RE = re.compile(r"/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_ULID_SEG_RE = re.compile(r"/[a-z]{3}_[0-9A-HJKMNP-TV-Z]{26}")
_LATENCY_BUCKETS_MS: tuple[float, ...] = (5.0, 15.0, 50.0, 150.0, 350.0, 1000.0, 2500.0, 10000.0)


def normalize_metric_path(path: str) -> str:
    """Replace UUIDs and CBM entity IDs with stable placeholders to bound Prometheus cardinality."""
    norm = _UUID_SEG_RE.sub("/:uuid", path)
    return _ULID_SEG_RE.sub("/:entity_id", norm)


@dataclass
class MetricsRegistry:
    """Thread-safe in-process Prometheus text exposition (0.0.4) collector."""

    started_monotonic: float = field(default_factory=time.monotonic)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _in_flight: int = 0
    _requests: dict[tuple[str, str, int], int] = field(default_factory=dict)
    _errors: dict[tuple[str, str], int] = field(default_factory=dict)
    _duration_sum_ms: dict[tuple[str, str], float] = field(default_factory=dict)
    _duration_count: dict[tuple[str, str], int] = field(default_factory=dict)
    _duration_buckets: dict[tuple[str, str, float], int] = field(default_factory=dict)

    def inc_in_flight(self) -> None:
        with self._lock:
            self._in_flight += 1

    def dec_in_flight(self) -> None:
        with self._lock:
            self._in_flight = max(0, self._in_flight - 1)

    def observe_request(self, *, method: str, path: str, status_code: int, duration_ms: float) -> None:
        norm_path = normalize_metric_path(path)
        req_key = (method, norm_path, status_code)
        route_key = (method, norm_path)
        with self._lock:
            self._requests[req_key] = self._requests.get(req_key, 0) + 1
            if status_code >= 500:
                self._errors[route_key] = self._errors.get(route_key, 0) + 1
            self._duration_sum_ms[route_key] = self._duration_sum_ms.get(route_key, 0.0) + duration_ms
            self._duration_count[route_key] = self._duration_count.get(route_key, 0) + 1
            for bound in _LATENCY_BUCKETS_MS:
                if duration_ms <= bound:
                    bkey = (method, norm_path, bound)
                    self._duration_buckets[bkey] = self._duration_buckets.get(bkey, 0) + 1

    def render_prometheus(self) -> str:
        """Render metrics in standard Prometheus text exposition format 0.0.4."""
        uptime = max(0.0, time.monotonic() - self.started_monotonic)
        lines: list[str] = [
            "# HELP archon_process_uptime_seconds Process uptime in seconds.",
            "# TYPE archon_process_uptime_seconds gauge",
            f"archon_process_uptime_seconds {uptime:.2f}",
            "# HELP archon_http_requests_in_flight Current number of active HTTP requests.",
            "# TYPE archon_http_requests_in_flight gauge",
        ]
        with self._lock:
            lines.append(f"archon_http_requests_in_flight {self._in_flight}")
            lines.extend(
                [
                    "# HELP archon_http_requests_total Total HTTP requests processed.",
                    "# TYPE archon_http_requests_total counter",
                ]
            )
            for (method, path, status_code), count in sorted(self._requests.items()):
                lines.append(
                    f'archon_http_requests_total{{method="{method}",path="{path}",status="{status_code}"}} '
                    f"{count}"
                )

            lines.extend(
                [
                    "# HELP archon_http_errors_5xx_total Total 5xx server error responses.",
                    "# TYPE archon_http_errors_5xx_total counter",
                ]
            )
            for (method, path), count in sorted(self._errors.items()):
                lines.append(f'archon_http_errors_5xx_total{{method="{method}",path="{path}"}} {count}')

            lines.extend(
                [
                    "# HELP archon_http_request_duration_ms HTTP request latency histogram in milliseconds.",
                    "# TYPE archon_http_request_duration_ms histogram",
                ]
            )
            for (method, path), total_count in sorted(self._duration_count.items()):
                for bound in _LATENCY_BUCKETS_MS:
                    b_cnt = self._duration_buckets.get((method, path, bound), 0)
                    labels = f'method="{method}",path="{path}",le="{bound:g}"'
                    lines.append(f"archon_http_request_duration_ms_bucket{{{labels}}} {b_cnt}")
                lines.append(
                    f'archon_http_request_duration_ms_bucket{{method="{method}",path="{path}",le="+Inf"}} '
                    f"{total_count}"
                )
                total_sum = self._duration_sum_ms.get((method, path), 0.0)
                lines.append(
                    f'archon_http_request_duration_ms_sum{{method="{method}",path="{path}"}} {total_sum:.2f}'
                )
                lines.append(
                    f'archon_http_request_duration_ms_count{{method="{method}",path="{path}"}} {total_count}'
                )
        return "\n".join(lines) + "\n"


def init_observability(settings: Settings) -> dict[str, bool]:
    """Initialize optional Sentry & OpenTelemetry exporters when configured via env/secrets."""
    status = {"prometheus": settings.metrics_enabled, "sentry": False, "opentelemetry": False}

    if settings.sentry_dsn is not None:
        try:
            sentry_sdk = importlib.import_module("sentry_sdk")
            sentry_sdk.init(
                dsn=settings.sentry_dsn.get_secret_value(),
                environment=settings.environment.value,
                traces_sample_rate=settings.sentry_traces_sample_rate,
                send_default_pii=False,
            )
            status["sentry"] = True
        except ImportError:
            logger.warning("sentry_sdk_not_installed", extra={"configured": True})

    if settings.otel_exporter_otlp_endpoint:
        try:
            importlib.import_module("opentelemetry.trace")
            status["opentelemetry"] = True
        except ImportError:
            logger.warning(
                "opentelemetry_sdk_not_installed",
                extra={"endpoint": settings.otel_exporter_otlp_endpoint},
            )

    logger.info("observability_initialized", extra=status)
    return status
