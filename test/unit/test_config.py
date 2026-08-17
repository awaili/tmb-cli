"""tmb.config: defaults, file merge, env overrides, save/get/set_kv."""
import json

import tmb.config as config


def test_defaults(cfg_isolated):
    cfg = config.load()
    assert cfg["endpoint"] == "http://127.0.0.1:11434/v1"
    assert cfg["model"] == "glm-5.2:cloud"
    assert cfg["api_key"] == ""


def test_load_merges_file_onto_defaults(cfg_isolated):
    cfg_isolated.write_text(json.dumps({"model": "other-model"}))
    cfg = config.load()
    assert cfg["model"] == "other-model"
    # unspecified keys fall back to defaults
    assert cfg["endpoint"] == "http://127.0.0.1:11434/v1"


def test_env_overrides_file(cfg_isolated, monkeypatch):
    cfg_isolated.write_text(json.dumps({"model": "file-model", "endpoint": "file-endpoint"}))
    monkeypatch.setenv("TMB_MODEL", "env-model")
    cfg = config.load()
    assert cfg["model"] == "env-model"
    assert cfg["endpoint"] == "file-endpoint"  # env only wins for the var actually set


def test_corrupt_file_falls_back_to_defaults(cfg_isolated):
    cfg_isolated.write_text("{ not valid json !!!")
    cfg = config.load()
    # every default key is restored, not just model
    assert cfg == dict(config.DEFAULTS)


def test_save_roundtrip(cfg_isolated):
    cfg = config.load()
    cfg["model"] = "saved-model"
    config.save(cfg)
    assert json.loads(cfg_isolated.read_text())["model"] == "saved-model"
    assert config.load()["model"] == "saved-model"


def test_save_creates_parent_dir(cfg_isolated, tmp_path, monkeypatch):
    # point CONFIG_PATH at a file whose parent dirs do NOT exist yet, so
    # save()'s mkdir(parents=True) is actually exercised (not a no-op).
    nested = tmp_path / "nested" / "dirs" / "config.json"
    monkeypatch.setattr(config, "CONFIG_PATH", nested)
    config.save({"endpoint": "x", "model": "m", "api_key": ""})
    assert nested.exists()
    assert json.loads(nested.read_text())["model"] == "m"


def test_get_returns_value_or_none(cfg_isolated):
    config.set_kv("model", "get-me")
    assert config.get("model") == "get-me"
    assert config.get("no_such_key") is None


def test_set_kv_persists_and_merges(cfg_isolated):
    config.set_kv("model", "a")
    cfg = config.set_kv("endpoint", "b")
    assert cfg["model"] == "a" and cfg["endpoint"] == "b"
    assert config.load()["model"] == "a"
    assert config.load()["endpoint"] == "b"


# --- backend presets (TokenHub / local) ---

def test_presets_registry_has_local_and_tokenhub():
    p = config.presets()
    assert "local" in p and "tokenhub" in p and "tokenhub-intl" in p
    for v in p.values():
        assert "endpoint" in v and "model" in v and "blurb" in v


def test_apply_preset_tokenhub_switches_endpoint_and_model(cfg_isolated):
    cfg = config.apply_preset("tokenhub")
    assert cfg is not None
    assert cfg["endpoint"] == "https://tokenhub.tencentcloudmaas.com/v1"
    assert cfg["model"] == "glm-5.3"
    # persisted
    assert config.load()["endpoint"] == "https://tokenhub.tencentcloudmaas.com/v1"


def test_apply_preset_preserves_api_key(cfg_isolated):
    config.set_kv("api_key", "sk-keep-me")
    config.apply_preset("tokenhub")
    # flip back to local — api_key must survive both switches
    config.apply_preset("local")
    assert config.load()["api_key"] == "sk-keep-me"
    assert config.load()["endpoint"] == "http://127.0.0.1:11434/v1"


def test_apply_preset_intl_endpoint(cfg_isolated):
    cfg = config.apply_preset("tokenhub-intl")
    assert cfg["endpoint"] == "https://tokenhub-intl.tencentcloudmaas.com/v1"
    assert cfg["model"] == "glm-5.3"  # intl preset sets model too, not just endpoint


def test_apply_preset_unknown_returns_none(cfg_isolated):
    assert config.apply_preset("nope") is None
    # defaults untouched
    assert config.load()["endpoint"] == "http://127.0.0.1:11434/v1"
