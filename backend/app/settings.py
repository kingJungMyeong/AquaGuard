import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values

KEY_NAMES = (
    "KHOA_API_KEY", "MOF_API_KEY", "NIFS_COASTAL_API_KEY",
    "NIFS_REALTIME_API_KEY", "NIFS_REDTIDE_API_KEY", "NIFS_FISHERY_API_KEY",
)


@dataclass(repr=False, frozen=True)
class Settings:
    mode: Literal["demo", "live"]
    keys: dict[str, str]


def read_settings() -> Settings:
    local = dotenv_values(Path(__file__).resolve().parents[1] / ".env", interpolate=False)
    mode = os.environ.get("DATA_MODE", local.get("DATA_MODE") or "demo").strip().lower()
    if mode not in ("demo", "live"):
        raise ValueError("DATA_MODE에는 demo 또는 live를 설정해 주세요.")
    keys = {name: os.environ.get(name, local.get(name) or "").strip() for name in KEY_NAMES}
    return Settings(mode=mode, keys=keys)
