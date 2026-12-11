"""Settings live in one JSON file under NONO_HOME (default ~/.nono)."""
from __future__ import annotations

import copy
import json
import os
import secrets
import threading


def home() -> str:
    path = os.path.expanduser(os.environ.get("NONO_HOME", "~/.nono"))
    os.makedirs(path, exist_ok=True)
    return path


DEFAULTS = {
    "onboarded": False,
    "user": {"name": "", "language": "auto"},
    "assistant": {"name": "NONO", "tone": "concise", "custom": ""},
    "model": {"provider": "demo", "base_url": "", "api_key": "", "model": "", "temperature": 0.7},
    "knowledge": {"folders": []},
    "agents": {"default": "auto", "workdir": "~/nono-workspace", "custom": [], "args": {}},
    "memory": {"auto": True},
    "server": {"token": ""},
}

SECRET_FIELDS = (("model", "api_key"), ("server", "token"))


def _merge(base: dict, patch: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (patch or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


class Config:
    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(home(), "config.json")
        self._lock = threading.Lock()
        self._data = self._load()

    def _load(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as f:
                return _merge(DEFAULTS, json.load(f))
        except (OSError, ValueError):
            return copy.deepcopy(DEFAULTS)

    def get(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._data)

    def update(self, patch: dict) -> dict:
        with self._lock:
            patch = copy.deepcopy(patch or {})
            # An empty or masked secret in a patch means "keep the stored one".
            # A different model provider never inherits the old provider's key.
            model = patch.get("model")
            if isinstance(model, dict) and model.get("provider", self._data["model"]["provider"]) != self._data["model"]["provider"]:
                model.setdefault("api_key", "")
            for section, field in SECRET_FIELDS:
                part = patch.get(section)
                if not isinstance(part, dict) or field not in part:
                    continue
                if (part[field] or "").strip("•") == "":
                    switched = section == "model" and part.get("provider", self._data["model"]["provider"]) != self._data["model"]["provider"]
                    if switched:
                        part[field] = ""
                    else:
                        del part[field]
            self._data = _merge(self._data, patch)
            self._save()
            return copy.deepcopy(self._data)

    def ensure_token(self) -> str:
        with self._lock:
            if not self._data["server"].get("token"):
                self._data["server"]["token"] = secrets.token_urlsafe(18)
                self._save()
            return self._data["server"]["token"]

    def _save(self) -> None:
        tmp = self.path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def public(self) -> dict:
        """Config safe to send to the browser: secrets are masked."""
        data = self.get()
        for section, field in SECRET_FIELDS:
            if data[section].get(field):
                data[section][field] = "•" * 8
        return data
