"""Validate JSON metadata and required project files."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "grok_conversation"


def _leaf_keys(value: object, prefix: str = "") -> set[str]:
    keys: set[str] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            keys.add(path)
            keys.update(_leaf_keys(child, path))
    return keys


def test_required_files_exist() -> None:
    required = [
        ROOT / "hacs.json",
        ROOT / "LICENSE",
        ROOT / "README.md",
        ROOT / ".github" / "workflows" / "tests.yaml",
        ROOT / ".github" / "workflows" / "validate.yaml",
        COMPONENT / "manifest.json",
        COMPONENT / "const.py",
        COMPONENT / "__init__.py",
        COMPONENT / "config_flow.py",
        COMPONENT / "conversation.py",
        COMPONENT / "llm.py",
        COMPONENT / "strings.json",
        COMPONENT / "translations" / "en.json",
        COMPONENT / "translations" / "tr.json",
    ]
    for path in required:
        assert path.is_file(), f"missing {path}"


def test_json_files_are_valid() -> None:
    for path in [
        ROOT / "hacs.json",
        COMPONENT / "manifest.json",
        COMPONENT / "strings.json",
        COMPONENT / "translations" / "en.json",
        COMPONENT / "translations" / "tr.json",
    ]:
        json.loads(path.read_text(encoding="utf-8"))


def test_manifest_and_hacs_metadata() -> None:
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    assert manifest["domain"] == "grok_conversation"
    assert manifest["config_flow"] is True
    assert manifest["version"] == "1.1.0"
    assert list(manifest)[:2] == ["domain", "name"]
    assert list(manifest)[2:] == sorted(list(manifest)[2:])
    assert "openai" in manifest["requirements"][0]
    assert hacs["name"] == "Grok Conversation Agent"
    assert hacs["homeassistant"] == "2024.5.0"


def test_license_and_readme() -> None:
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "MIT License" in license_text
    assert "Copyright (c) 2026 Haydar Özkömürcü" in license_text
    assert "HACS" in readme
    assert "grok_conversation" in readme
    assert "1.1.0" in readme
    assert "Assist" in readme
    assert "Turkish" in readme
    assert "Reconfigure" in readme


def _translation_strings(value: object) -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for child in value.values():
            found.extend(_translation_strings(child))
    elif isinstance(value, str):
        found.append(value)
    return found


def test_translation_key_parity() -> None:
    strings = json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8"))
    english = json.loads(
        (COMPONENT / "translations" / "en.json").read_text(encoding="utf-8")
    )
    turkish = json.loads(
        (COMPONENT / "translations" / "tr.json").read_text(encoding="utf-8")
    )
    string_keys = _leaf_keys(strings)
    assert string_keys == _leaf_keys(english)
    assert string_keys == _leaf_keys(turkish)
    assert strings == english
    for key in (
        "config.step.user.data.name",
        "config.step.reauth_confirm.data.api_key",
        "config.step.reconfigure.data.api_key",
        "options.step.init.data.temperature",
        "options.step.init.data.max_tokens",
        "options.step.init.data.max_history_messages",
        "options.step.init.data.llm_hass_api",
    ):
        assert key in string_keys
    for payload in (strings, english, turkish):
        for text in _translation_strings(payload):
            assert "https://" not in text
            assert "http://" not in text
    assert "{console_url}" in strings["config"]["step"]["user"]["description"]


def test_ci_workflows_run_pytest_hacs_and_hassfest() -> None:
    tests = (ROOT / ".github" / "workflows" / "tests.yaml").read_text(encoding="utf-8")
    validate = (ROOT / ".github" / "workflows" / "validate.yaml").read_text(
        encoding="utf-8"
    )
    assert "pytest" in tests
    assert "pull_request" in tests
    assert "hacs/action@main" in validate
    assert "home-assistant/actions/hassfest@master" in validate
