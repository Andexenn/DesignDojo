"""Slot-3 input translator normalizing non-English candidate turns into English (EC-017)."""

from __future__ import annotations

import logging
from typing import Any

from designdojo.config import settings
from designdojo.constants.guardrails import contains_non_english_input
from designdojo.llm.client import get_llm_client
from designdojo.prompts import prompt_registry

logger = logging.getLogger("designdojo.translator")


class InputTranslatorWorker:
    """Translates non-English candidate turns into faithful technical English before routing.

    - English turns (and English turns with single proper-noun loanwords) make 0 LLM calls.
    - In CI/offline mode (`provider == 'mock'`), when `budget_degraded=True`, or if the LLM
      call fails, degrades cleanly to the original message so sessions never crash.
    """

    def __init__(self) -> None:
        self._llm_override: Any = None

    def _get_llm(self) -> Any:
        if self._llm_override is not None:
            return self._llm_override
        return get_llm_client(task="analyzer")

    @property
    def llm(self) -> Any:
        return self._get_llm()

    @llm.setter
    def llm(self, client: Any) -> None:
        self._llm_override = client

    def translate_to_english(
        self,
        user_message: str,
        *,
        budget_degraded: bool = False,
    ) -> tuple[str, bool, dict[str, int]]:
        """Returns `(effective_text, was_translated, usage)`."""
        empty_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        if not contains_non_english_input(user_message):
            return user_message, False, empty_usage

        if budget_degraded or not settings.input_translation_enabled:
            return user_message, False, empty_usage

        client = self._get_llm()
        if client.provider == "mock":
            return user_message, False, empty_usage

        system_prompt = prompt_registry.render("input_translator")
        wrapped_input = f"<candidate_message>\n{user_message}\n</candidate_message>"
        try:
            resp = client.generate(
                messages=[{"role": "user", "content": wrapped_input}],
                system_prompt=system_prompt,
                temperature=0.0,
                max_tokens=max(settings.extractor_max_tokens, 300),
            )
            translated = resp.content.strip()
            if translated.startswith("<candidate_message>"):
                translated = translated.removeprefix("<candidate_message>").strip()
            if translated.endswith("</candidate_message>"):
                translated = translated.removesuffix("</candidate_message>").strip()
            usage = {
                "prompt_tokens": int((resp.usage or {}).get("prompt_tokens", 0)),
                "completion_tokens": int((resp.usage or {}).get("completion_tokens", 0)),
                "total_tokens": int((resp.usage or {}).get("total_tokens", 0)),
            }
            if translated:
                return translated, True, usage
        except Exception as exc:
            logger.warning("Input translation failed (%s); keeping original text.", exc)

        return user_message, False, empty_usage


translator_worker = InputTranslatorWorker()
