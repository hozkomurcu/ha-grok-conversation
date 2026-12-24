"""Validate JSON metadata and required project files."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "grok_conversation"


def test_required_files_exist() -> None:
    required = [
        ROOT / "hacs.json",
        ROOT / "LICENSE",
        ROOT / "README.md",
        COMPONENT / "manifest.json",
        COMPONENT / "const.py",
        COMPONENT / "__init__.py",
        COMPONENT / "config_flow.py",
        COMPONENT / "conversation.py",
        COMPONENT / "strings.json",
        COMPONENT / "translations" / "en.json",
    ]
    for path in required:
        assert path.is_file(), f"missing {path}"


def test_json_files_are_valid() -> None:
    for path in [
        ROOT / "hacs.json",
        COMPONENT / "manifest.json",
        COMPONENT / "strings.json",
        COMPONENT / "translations" / "en.json",
    ]:
        json.loads(path.read_text(encoding="utf-8"))


def test_manifest_and_hacs_metadata() -> None:
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    assert manifest["domain"] == "grok_conversation"
    assert manifest["config_flow"] is True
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
