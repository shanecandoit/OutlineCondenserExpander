#!/usr/bin/env python3
"""
Provider module for LM Studio integration.

Provides a `Provider` class that calls LM Studio HTTP endpoints
or falls back to a local heuristic stub for testing.
Exposes `call_model(prompt, outline)` to call the model with an explicit
prompt and the current outline so far.
"""
from __future__ import annotations

import os
import re
import sys
from typing import Any, Dict, Optional

from openai import OpenAI
from postprocess import clean_response


DEFAULT_PROVIDER = None


class Provider:
    def __init__(self, config: Dict[str, Any]):
        self.config = config or {}
        # Honor a config flag to allow or disable the local heuristic fallback.
        # This lets callers force errors to surface instead of silently using
        # the local stub implementation.
        self.allow_fallback = self.config.get("allow_local_fallback", False)
        self.allow_fallback = bool(self.allow_fallback)

        # Initialize an OpenAI-compatible client if possible. Keep failures
        # non-fatal so unit tests that rely on the local stub continue to work.
        lm_cfg = self.config.get("lmstudio", {})
        endpoint = lm_cfg.get("endpoint", "http://localhost:1234/v1")

        print("[DEBUG] Raw endpoint from config:")
        print(endpoint)
        print("[DEBUG] Full lmstudio config:")
        print(lm_cfg)

        api_key = (
            lm_cfg.get("api_key")
            or os.environ.get("LMSTUDIO_API_KEY")
            or "lm-studio"
        )
        try:
            self.client = OpenAI(base_url=endpoint, api_key=api_key)
            print("[DEBUG] OpenAI client initialized:")
            print(f"  base_url={endpoint}")
            print(f"  api_key_set={bool(api_key)}")
            self._client_init_error = None
        except Exception as e:
            # Record initialization error so it's visible in logs/tests
            self.client = None
            self._client_init_error = str(e)
            print(f"[DEBUG] OpenAI client init failed: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()

    def transform(self, text: str, mode: str, ratio: float) -> str:
        """Primary transform API used by the UI.

        Calls LM Studio HTTP endpoint, otherwise falls back to a local
        heuristic stub.
        """
        args = (text, mode, ratio)
        print(f"[DEBUG] transform() called: args={args}")
        provider_name = self.config.get("provider")
        print(f"[DEBUG] provider_name from config: {provider_name}")

        # If no client is configured or provider isn't lmstudio, use local stub
        provider_name = self.config.get("provider")
        if not getattr(self, "client", None) or provider_name != "lmstudio":
            if self.allow_fallback:
                return self._local_stub(text, mode, ratio)
            return "[error] no provider configured"

        response = None
        try:
            raw_response = self.client.chat.completions.create(
                model=self.config.get("lmstudio", {}).get("model"),
                messages=[{"role": "user", "content": text}],
                temperature=0.7,
                stream=False,
            )
            print("[DEBUG] Raw LM Studio response:")
            print(raw_response)

            if (
                not raw_response
                or not hasattr(raw_response, "choices")
                or not raw_response.choices
            ):
                print("[ERROR] Invalid response from LM Studio:")
                print(raw_response)
                if self.allow_fallback:
                    return self._local_stub(text, mode, ratio)
                return "[error] invalid response from provider"

            response = getattr(
                raw_response.choices[0].message, "content", None
            ) or str(raw_response)
        except Exception as e:
            print(f"[ERROR] Exception during transform: {e}")
            if self.allow_fallback:
                return self._local_stub(text, mode, ratio)
            return f"[error] http provider error: {e}"

        print(
            f"[DEBUG] LM Studio response length: "
            f"{len(response) if response else 0}"
        )
        # Apply post-processing to clean up the response
        return clean_response(response)

    def call_model(
        self,
        prompt: str,
        outline: Optional[str] = None,
        model: Optional[str] = None,
    ) -> str:
        """Call the configured model with an explicit `prompt` and optional
        `outline` context. This is a convenience wrapper around the same
        HTTP provider logic used for transforms.
        """
        len_ = len(outline) if outline else 0
        details = {
            "prompt_length": len(prompt),
            "outline_length": len_,
        }
        print(f"[DEBUG] call_model() called: {details}")
        provider_name = self.config.get("provider")
        print(f"[DEBUG] provider_name from config: {provider_name}")
        # If no client is configured or provider isn't lmstudio, use local stub
        if not self.client or provider_name != "lmstudio":
            if self.allow_fallback:
                return self._local_stub(prompt, "call", 1.0)
            return "[error] no provider configured"

        response = None
        try:
            raw_response = self.client.chat.completions.create(
                model=model or self.config.get("lmstudio", {}).get("model"),
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                stream=False,
            )
            print("[DEBUG] Raw LM Studio call_model response:")
            print(raw_response)

            if (
                not raw_response
                or not hasattr(raw_response, "choices")
                or not raw_response.choices
            ):
                print("[ERROR] Invalid response from LM Studio in call_model:")
                print(raw_response)
                if self.allow_fallback:
                    return self._local_stub(prompt, "call", 1.0)
                return "[error] invalid response from provider"

            response = getattr(
                raw_response.choices[0].message, "content", None
            )
            response = response or str(raw_response)
        except Exception as e:
            print(f"[DEBUG] LM Studio call failed: {e}")
            if self.allow_fallback:
                print("[DEBUG] Falling back to local stub")
                return self._local_stub(prompt, "call", 1.0)
            return f"[error] http provider error: {e}"
        print(
            f"[DEBUG] LM Studio response length: "
            f"{len(response) if response else 0}"
        )
        # Apply post-processing to clean up the response
        return clean_response(response)

    def _build_prompt_from_prompt_and_outline(
        self, prompt: str, outline: Optional[str]
    ) -> str:
        if outline and outline.strip():
            return f"Outline so far:\n{outline}\n\nPrompt:\n{prompt}"
        return prompt

    def _local_stub(self, text: str, mode: str, ratio: float) -> str:
        if not text or not text.strip():
            return ""

        sents = re.split(r"(?<=[.!?])\s+", text.strip())
        if mode == "condense":
            target = max(1, int(len(sents) * ratio))
            return " ".join(sents[:target])

        if mode == "reconstruct" or mode == "call":
            target_len = max(len(sents), int(len(sents) * ratio))
            out = list(sents)
            i = 0
            while len(out) < target_len:
                base = sents[i % len(sents)]
                addition = base.rstrip(".?!") + ". (Reconstructed detail.)"
                out.insert(i * 2 + 1, addition)
                i += 1
                if i > 50:
                    break
            return " ".join(out)

        # expand
        target_len = max(len(sents), int(len(sents) * ratio))
        out = list(sents)
        i = 0
        while len(out) < target_len:
            base = sents[i % len(sents)]
            hint = ". (For example, consider the detail: ...)"
            addition = base.rstrip(".?!") + hint
            out.insert(i * 2 + 1, addition)
            i += 1
            if i > 50:
                break
        return " ".join(out)


def extract_text(obj: Any) -> Optional[str]:
    """Recursively find and return the likely text.

    Handles plain strings, dict keys like 'text'/'output'/'result', OpenAI-like
    'choices', and lists under 'outputs' or 'completions'.
    """
    if obj is None:
        return None
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        preferred_keys = (
            "text",
            "output",
            "result",
            "completion",
            "content",
            "response",
            "data",
            "message",
        )
        for key in preferred_keys:
            if key in obj:
                val = extract_text(obj[key])
                if val:
                    return val

        choices = obj.get("choices")
        if isinstance(choices, list):
            for choice in choices:
                if isinstance(choice, dict):
                    if "message" in choice:
                        msg_obj = choice["message"]
                        if isinstance(msg_obj, dict):
                            msg = msg_obj.get("content")
                            if msg:
                                return extract_text(msg)
                    for sub in ("text", "content"):
                        if sub in choice:
                            return extract_text(choice[sub])
            try:
                return str(choices[0])
            except Exception:
                pass

        for list_key in ("outputs", "completions"):
            list_val = obj.get(list_key)
            if isinstance(list_val, list):
                parts = []
                for item in list_val:
                    part = extract_text(item)
                    if part:
                        parts.append(part)
                if parts:
                    return "\n".join(parts)

        for v in obj.values():
            val = extract_text(v)
            if val:
                return val
        return None

    if isinstance(obj, list):
        parts = []
        for i in obj:
            p = extract_text(i)
            if p:
                parts.append(p)
        if parts:
            return "\n".join(parts)
        return None

    if isinstance(obj, (int, float, bool)):
        return str(obj)
    return None
