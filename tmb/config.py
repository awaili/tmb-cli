"""Configuration: ~/.tmb/config.json + env vars. No external deps."""
import os, json
from pathlib import Path

DEFAULTS = {
    "endpoint": "http://127.0.0.1:11434/v1",
    "model": "glm-5.2:cloud",
    "api_key": "",
}
_ENV = {"endpoint": "TMB_ENDPOINT", "model": "TMB_MODEL", "api_key": "TMB_API_KEY"}
CONFIG_PATH = Path.home() / ".tmb" / "config.json"

# Backend presets — switch the whole engine to a different LLM provider with
# `tmb config use <name>`. Each preset only sets endpoint + model; the api_key
# is preserved so you can switch backends without re-entering credentials.
# TokenHub (https://cloud.tencent.com/product/tokenhub) is Tencent Cloud's
# OpenAI-compatible LLM gateway — same /v1/chat/completions + Bearer auth as
# the local Ollama gateway, so the engine needs no code change to use it.
PRESETS = {
    "local": {
        "endpoint": "http://127.0.0.1:11434/v1",
        "model": "glm-5.2:cloud",
        "blurb": "local Ollama-gateway (default; front-ends cloud models on this box)",
    },
    "tokenhub": {
        "endpoint": "https://tokenhub.tencentcloudmaas.com/v1",
        "model": "glm-5.3",
        "blurb": "Tencent Cloud TokenHub — Guangzhou (CN); set api_key to your TokenHub API Key",
    },
    "tokenhub-intl": {
        "endpoint": "https://tokenhub-intl.tencentcloudmaas.com/v1",
        "model": "glm-5.3",
        "blurb": "Tencent Cloud TokenHub — Singapore (global); set api_key to your TokenHub API Key",
    },
}


def load():
    cfg = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text()))
        except Exception:
            pass
    for k, env in _ENV.items():
        if os.environ.get(env):
            cfg[k] = os.environ[env]
    return cfg


def save(cfg):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2))


def get(key):
    return load().get(key)


def set_kv(key, val):
    cfg = load()
    cfg[key] = val
    save(cfg)
    return cfg


def presets():
    """Return the preset registry (name -> {endpoint, model, blurb})."""
    return {k: {kk: vv for kk, vv in v.items()} for k, v in PRESETS.items()}


def apply_preset(name):
    """Apply a backend preset: update endpoint + model, preserve api_key.

    Returns the new cfg, or None if the preset name is unknown.
    """
    if name not in PRESETS:
        return None
    cfg = load()
    cfg["endpoint"] = PRESETS[name]["endpoint"]
    cfg["model"] = PRESETS[name]["model"]
    save(cfg)
    return cfg