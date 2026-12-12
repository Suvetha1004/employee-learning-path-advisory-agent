"""Configurable LLM provider client (Groq, OpenAI, Gemini) with safe error handling."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx

from backend.config import LLMConfig, get_llm_config

logger = logging.getLogger(__name__)


@dataclass
class LLMResult:
    ok: bool
    text: str = ""
    provider: str = "none"
    model: str = ""
    error_code: Optional[str] = None  # missing_key | invalid_key | rate_limit | timeout | provider_error
    error_message: Optional[str] = None


class ConfigurableLLMClient:
    """Provider-agnostic LLM gateway reading environment settings dynamically."""

    def __init__(self, config: Optional[LLMConfig] = None) -> None:
        self.config = config or get_llm_config()

    def _call_chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.2,
    ) -> LLMResult:
        cfg = self.config
        if cfg.provider in {"", "none"}:
            return LLMResult(
                ok=False,
                provider="none",
                error_code="not_configured",
                error_message="LLM_PROVIDER is set to 'none'. Configure groq, gemini, or openai in .env for live LLM responses.",
            )
        if not cfg.api_key:
            return LLMResult(
                ok=False,
                provider=cfg.provider,
                model=cfg.model,
                error_code="missing_key",
                error_message=f"LLM_API_KEY is missing for provider '{cfg.provider}'.",
            )

        try:
            if cfg.provider == "gemini":
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{cfg.model}:generateContent?key={cfg.api_key}"
                )
                joined = "\n\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages)
                resp = httpx.post(
                    url,
                    json={"contents": [{"role": "user", "parts": [{"text": joined}]}]},
                    timeout=cfg.timeout_seconds,
                )
            elif cfg.provider in {"groq", "openai"}:
                default_base = (
                    "https://api.groq.com/openai/v1" if cfg.provider == "groq" else "https://api.openai.com/v1"
                )
                base = (cfg.base_url or default_base).rstrip("/")
                resp = httpx.post(
                    f"{base}/chat/completions",
                    headers={"Authorization": f"Bearer {cfg.api_key}"},
                    json={
                        "model": cfg.model,
                        "messages": messages,
                        "temperature": temperature,
                    },
                    timeout=cfg.timeout_seconds,
                )
            else:
                return LLMResult(
                    ok=False,
                    provider=cfg.provider,
                    model=cfg.model,
                    error_code="unsupported_provider",
                    error_message=f"Unsupported LLM_PROVIDER '{cfg.provider}'. Use groq, gemini, or openai.",
                )

            if resp.status_code in {401, 403}:
                return LLMResult(
                    ok=False,
                    provider=cfg.provider,
                    model=cfg.model,
                    error_code="invalid_key",
                    error_message=f"Authentication failed ({resp.status_code}) for LLM provider '{cfg.provider}'. Check LLM_API_KEY.",
                )
            if resp.status_code == 429:
                return LLMResult(
                    ok=False,
                    provider=cfg.provider,
                    model=cfg.model,
                    error_code="rate_limit",
                    error_message=f"Rate limit reached (429) for LLM provider '{cfg.provider}'.",
                )
            resp.raise_for_status()
            data = resp.json()

            if cfg.provider == "gemini":
                text = data["candidates"][0]["content"]["parts"][0]["text"]
            else:
                text = data["choices"][0]["message"]["content"]

            return LLMResult(ok=True, text=(text or "").strip(), provider=cfg.provider, model=cfg.model)

        except httpx.TimeoutException:
            return LLMResult(
                ok=False,
                provider=cfg.provider,
                model=cfg.model,
                error_code="timeout",
                error_message=f"LLM provider '{cfg.provider}' timed out after {cfg.timeout_seconds:g}s.",
            )
        except httpx.HTTPError as exc:
            logger.warning("LLM HTTP error for %s: %s", cfg.provider, type(exc).__name__)
            return LLMResult(
                ok=False,
                provider=cfg.provider,
                model=cfg.model,
                error_code="provider_error",
                error_message=f"LLM provider '{cfg.provider}' is temporarily unavailable.",
            )
        except Exception as exc:
            logger.warning("Unexpected LLM error for %s: %s", cfg.provider, type(exc).__name__)
            return LLMResult(
                ok=False,
                provider=cfg.provider,
                model=cfg.model,
                error_code="provider_error",
                error_message=f"Unable to parse response from LLM provider '{cfg.provider}'.",
            )

    def understand_query(
        self,
        user_message: str,
        recent_messages: List[Dict[str, Any]],
        session_summary: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        """Use configured LLM to classify intent, language, and topic when available."""
        if not self.config.is_configured:
            return None

        system = (
            "You are an intent and context router for an Employee Learning Path Advisory Assistant. "
            "Return STRICT JSON with keys: intent, topic, needs_company_data (bool), language ('en'|'tanglish'|'other'). "
            "Possible intents: greeting, thanks_farewell, capabilities, employee_profile, employee_directory, "
            "current_skills, learning_progress, skill_gap, role_requirements, course_search, course_details, "
            "course_comparison, prerequisites, skip_impact, budget_cost, weekly_hours, what_if_simulation, "
            "roadmap, save_plan, corporate_policy, certification, proficiency_definitions, technical_concept, "
            "coding_help, general_knowledge, ambiguous."
        )
        user_payload = json.dumps(
            {
                "message": user_message,
                "session": session_summary,
                "recent_history": recent_messages[-4:],
            },
            default=str,
        )
        res = self._call_chat_completion(
            [{"role": "system", "content": system}, {"role": "user", "content": user_payload}],
            temperature=0.0,
        )
        if not res.ok:
            return None
        try:
            raw = res.text.strip()
            if raw.startswith("```"):
                raw = raw.strip("`").lstrip("json").strip()
            return json.loads(raw)
        except Exception:
            return None

    def generate_grounded_reply(
        self,
        user_message: str,
        intent: str,
        grounded_context: Dict[str, Any],
        recent_messages: List[Dict[str, Any]],
        allow_open_domain: bool = False,
    ) -> LLMResult:
        """Synthesize a clear natural-language response strictly honoring grounded facts."""
        if allow_open_domain:
            system = (
                "You are the Employee Learning Assistant—a helpful, accurate AI tutor and corporate learning advisor. "
                "Answer the user's general, technical, or coding question clearly, concisely, and accurately with examples "
                "or runnable code when helpful. If the user wrote in Tamil-English (Tanglish), reply clearly in friendly English "
                "(optionally acknowledging Tanglish terms). Never invent corporate employee records, course IDs, or company policies."
            )
        else:
            system = (
                "You are the Employee Learning Assistant for BlueLeaf Demo Solutions. "
                "Answer the user's question directly and naturally using ONLY the provided grounded facts, tool calculations, "
                "and retrieved evidence. Do NOT dump raw PDF text. Do NOT invent courses, costs, prerequisites, employee records, "
                "or policies. Distinguish Official Corporate Catalogue courses from Curated Sample Courses. "
                "If asked about certification or promotion, always state: 'I cannot guarantee certification or promotion.'"
            )

        history_lines = "\n".join(
            f"{m['role'].upper()}: {m['content']}" for m in recent_messages[-6:]
        )
        prompt = (
            f"Intent: {intent}\n"
            f"Recent Conversation:\n{history_lines or 'None'}\n\n"
            f"Grounded Context / Calculations:\n{json.dumps(grounded_context, default=str)}\n\n"
            f"User Message: {user_message}"
        )
        return self._call_chat_completion(
            [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            temperature=0.25,
        )
