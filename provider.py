#!/usr/bin/env python3
"""
Provider module extracted from `app.py`.

Provides a `Provider` class that can call HTTP model endpoints
like lmstudio, ollama, optionally OpenAI,
or fall back to a local heuristic stub. It also exposes
`call_model(prompt, outline)` to call a model with an explicit prompt and the
current outline so far.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, Optional


DEFAULT_PROVIDER = None


class Provider:
    def __init__(self, config: Dict[str, Any]):
        self.config = config or {}

    def transform(self, text: str, mode: str, ratio: float) -> str:
        """Primary transform API used by the UI.

        Keeps compatibility with the previous inline Provider: it will try to
        call configured HTTP providers (lmstudio/ollama), otherwise fall back
        to a local heuristic stub.
        """
        provider_name = self.config.get("provider")
        if provider_name in ("lmstudio", "ollama"):
            try:
                import httpx

                return self._call_http_provider(text, mode, ratio, httpx)
            except Exception:
                # fall back to local
                pass

        return self._local_stub(text, mode, ratio)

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
        provider_name = self.config.get("provider")
        full_prompt = self._build_prompt_from_prompt_and_outline(
            prompt, outline
        )

        if provider_name in ("lmstudio", "ollama"):
            try:
                import httpx

                # reuse _call_http_provider shape by passing prompt in the text
                return self._call_http_provider(
                    full_prompt,
                    "call",
                    1.0,
                    httpx,
                    model=model,
                )
            except Exception:
                pass

        # Try OpenAI if configured
        if provider_name == "openai":
            try:
                import openai

                if model is None:
                    model = self.config.get("openai", {}).get("model")
                api_key = (
                    os.environ.get("OPENAI_API_KEY")
                    or self.config.get("openai", {}).get("api_key")
                )
                if api_key:
                    openai.api_key = api_key
                # Use chat completions if available
                try:
                    resp = openai.ChatCompletion.create(
                        model=model or "gpt-4o-mini",
                        messages=[{"role": "user", "content": full_prompt}],
                        max_tokens=1500,
                    )
                    # Try to extract content
                    return resp.choices[0].message.content
                except Exception:
                    # Fallback to text completion
                    resp = openai.Completion.create(
                        model=model or "text-davinci-003",
                        prompt=full_prompt,
                        max_tokens=1500,
                    )
                    return resp.choices[0].text
            except Exception:
                pass

        # final fallback
        return self._local_stub(full_prompt, "call", 1.0)

    def _call_http_provider(
        self,
        text: str,
        mode: str,
        ratio: float,
        httpx_lib,
        model: Optional[str] = None,
    ) -> str:
        cfg = self.config.get(self.config.get("provider") or "", {})
        endpoint = cfg.get("endpoint")
        model = model or cfg.get("model")
        if not endpoint:
            return self._local_stub(text, mode, ratio)

        payload = {"model": model, "prompt": text, "mode": mode}

        try:
            timeout = self.config.get("timeout_seconds", 30)
            with httpx_lib.Client(timeout=timeout) as client:
                r = client.post(endpoint, json=payload)
                r.raise_for_status()
                data = r.json()
                for key in ("text", "output", "result", "completion"):
                    if key in data:
                        return data[key]
                return json.dumps(data)
        except Exception:
            return self._local_stub(text, mode, ratio)

    def _build_prompt_from_prompt_and_outline(
        self, prompt: str, outline: Optional[str]
    ) -> str:
        if outline and outline.strip():
            return f"Outline so far:\n{outline}\n\nPrompt:\n{prompt}"
        return prompt

    def _local_stub(self, text: str, mode: str, ratio: float) -> str:
        if not text.strip():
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
                addition = (
                    base.rstrip(".?!")
                    + ". (Reconstructed detail.)"
                )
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
            addition = (
                base.rstrip(".?!")
                + ". (For example, consider the detail: ...)"
            )
            out.insert(i * 2 + 1, addition)
            i += 1
            if i > 50:
                break
        return " ".join(out)
