"""
Versioned Prompt Registry Loader for BPOMCheck (B0-B6).

Reads YAML templates from `prompts/`, computes a deterministic SHA-256 hash
of each prompt file for run manifests, and formats chat messages for LLM inference.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .config import PROMPTS_DIR


@dataclass(frozen=True)
class PromptSpec:
    prompt_id: str
    version: str
    description: str
    sha256: str
    filename: str
    raw: dict[str, Any]

    def metadata(self) -> dict[str, str]:
        return {
            "prompt_id": self.prompt_id,
            "version": self.version,
            "filename": self.filename,
            "sha256": self.sha256,
        }

    def render_messages(self, **kwargs: Any) -> list[dict[str, str]]:
        """Render standard chat messages (including few-shots if defined, e.g. B1)."""
        messages: list[dict[str, str]] = [
            {"role": "system", "content": self.raw["system"].strip()}
        ]
        for shot in self.raw.get("few_shots", []):
            messages.append({"role": "user", "content": shot["input"].strip()})
            messages.append({"role": "assistant", "content": shot["output"].strip()})
        user_tpl = self.raw["user_template"]
        messages.append({"role": "user", "content": user_tpl.format(**kwargs).strip()})
        return messages


class PromptRegistry:
    """Central registry for loading and auditing versioned prompts."""

    def __init__(self, prompts_dir: Path = PROMPTS_DIR) -> None:
        self.prompts_dir = prompts_dir
        self._cache: dict[str, PromptSpec] = {}

    def get(self, filename: str) -> PromptSpec:
        if filename in self._cache:
            return self._cache[filename]
        path = self.prompts_dir / filename
        if not path.exists():
            raise FileNotFoundError(f"Prompt file not found: {path}")
        raw_bytes = path.read_bytes()
        sha = hashlib.sha256(raw_bytes).hexdigest()[:16]
        data = yaml.safe_load(raw_bytes.decode("utf-8"))
        spec = PromptSpec(
            prompt_id=data["prompt_id"],
            version=str(data["version"]),
            description=data.get("description", ""),
            sha256=sha,
            filename=filename,
            raw=data,
        )
        self._cache[filename] = spec
        return spec

    def manifest(self) -> dict[str, dict[str, str]]:
        """Return version + hash summary of all YAML files in prompts/."""
        out: dict[str, dict[str, str]] = {}
        for p in sorted(self.prompts_dir.glob("*.yaml")):
            spec = self.get(p.name)
            out[spec.prompt_id] = spec.metadata()
        return out
