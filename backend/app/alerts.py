"""Operational degradation alerts.

Alerts intentionally contain only event names and safe scalar metrics
(counts, states, error class names) and never include request payloads,
user text, credentials or personal data.
"""
import json
import logging

logger = logging.getLogger("pulsenews.alerts")

_ALLOWED_FIELDS = {
    "reason", "failures", "recovery_timeout_s", "route", "status", "source_id",
    "retry_after", "missing", "provider", "count",
}


def emit_alert(event: str, **fields) -> None:
    safe = {
        key: value for key, value in fields.items()
        if key in _ALLOWED_FIELDS and isinstance(value, (str, int, float, bool, type(None)))
    }
    logger.error("ALERT %s %s", event, json.dumps(safe, ensure_ascii=False, sort_keys=True))
