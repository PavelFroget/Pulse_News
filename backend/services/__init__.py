"""Services package for PulseNews."""
from typing import Any

__all__ = ["run_parsing"]


def __getattr__(name: str) -> Any:
    if name == "run_parsing":
        from backend.services.parsing import run_parsing
        return run_parsing
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
