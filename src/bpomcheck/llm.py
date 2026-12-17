"""
Shared Open-Weight LLM Runner & Robust JSON Extractor (Qwen2.5-3B-Instruct).

Supports:
  - 4-bit NF4 quantized loading on Google Colab T4 GPU (or CPU/MPS fallback)
  - Optional PEFT/LoRA adapter loading (used by B5/B6)
  - Token counting & latency measurement
  - Resilient JSON extraction into FactCheckOutput
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from .config import BASE_GENERATOR_MODEL, FactCheckOutput


def extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Extract the first valid JSON object from raw LLM output (handles markdown fences)."""
    txt = (raw_text or "").strip()
    # Strip ```json ... ``` fences if present
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", txt, flags=re.S)
    if fence:
        txt = fence.group(1).strip()

    try:
        obj = json.loads(txt)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass

    # Fallback: find outermost { ... }
    start = txt.find("{")
    end = txt.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(txt[start : end + 1])
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            return None
    return None


def normalize_factcheck_output(
    raw_text: str, query_id: str, as_of: str
) -> tuple[dict[str, Any], bool]:
    """Parse raw model text into a dict conforming to FactCheckOutput."""
    parsed = extract_json_object(raw_text)
    if parsed is None:
        fallback = FactCheckOutput(
            query_id=query_id,
            as_of=as_of,
            verdict="NOT_ENOUGH_EVIDENCE",
            rationale="Output model tidak berbentuk JSON valid.",
            abstained=True,
            abstain_reason="JSON parse error",
        ).model_dump()
        return fallback, False

    parsed.setdefault("query_id", query_id)
    parsed.setdefault("as_of", as_of)
    verdict = str(parsed.get("verdict", "NOT_ENOUGH_EVIDENCE")).upper().strip()
    if verdict not in {"SUPPORTED", "REFUTED", "NOT_ENOUGH_EVIDENCE"}:
        verdict = "NOT_ENOUGH_EVIDENCE"
    parsed["verdict"] = verdict
    parsed["abstained"] = verdict == "NOT_ENOUGH_EVIDENCE"

    try:
        validated = FactCheckOutput(**parsed).model_dump()
        return validated, True
    except Exception:
        safe = FactCheckOutput(
            query_id=query_id,
            as_of=as_of,
            verdict=verdict,  # type: ignore[arg-type]
            citations=[str(c) for c in parsed.get("citations", []) if isinstance(c, str)],
            rationale=str(parsed.get("rationale", "")),
            abstained=(verdict == "NOT_ENOUGH_EVIDENCE"),
            abstain_reason=parsed.get("abstain_reason"),
        ).model_dump()
        return safe, False


class LocalQwenRunner:
    """4-bit Qwen2.5-3B-Instruct runner for Colab T4 & local GPU."""

    def __init__(
        self,
        model_name: str = BASE_GENERATOR_MODEL,
        adapter_path: str | None = None,
        load_in_4bit: bool = True,
    ) -> None:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

        self.model_name = model_name
        self.adapter_path = adapter_path
        self.tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)

        kwargs: dict[str, Any] = {"device_map": "auto", "trust_remote_code": True}
        if load_in_4bit and torch.cuda.is_available():
            kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=torch.float16,
                bnb_4bit_use_double_quant=True,
            )
        else:
            kwargs["torch_dtype"] = torch.float16 if torch.cuda.is_available() else torch.float32

        self.model = AutoModelForCausalLM.from_pretrained(model_name, **kwargs)
        if adapter_path:
            from peft import PeftModel
            self.model = PeftModel.from_pretrained(self.model, adapter_path)
        self.model.eval()

    def generate(
        self,
        messages: list[dict[str, str]],
        max_new_tokens: int = 512,
        temperature: float = 0.0,
        seed: int = 42,
    ) -> dict[str, Any]:
        import torch

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)

        prompt_text = self.tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = self.tokenizer(prompt_text, return_tensors="pt").to(self.model.device)
        prompt_tokens = int(inputs["input_ids"].shape[-1])

        t0 = time.perf_counter()
        with torch.no_grad():
            do_sample = temperature > 0.0
            gen_kwargs: dict[str, Any] = {
                "max_new_tokens": max_new_tokens,
                "do_sample": do_sample,
                "pad_token_id": self.tokenizer.eos_token_id,
            }
            if do_sample:
                gen_kwargs["temperature"] = temperature
                gen_kwargs["top_p"] = 0.9
            out_ids = self.model.generate(**inputs, **gen_kwargs)

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        new_ids = out_ids[0][prompt_tokens:]
        completion_tokens = int(new_ids.shape[-1])
        text = self.tokenizer.decode(new_ids, skip_special_tokens=True).strip()

        return {
            "text": text,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "latency_ms": latency_ms,
        }
