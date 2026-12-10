from dataclasses import dataclass

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings_store import get_decrypted_settings

DEFAULT_MODELS: dict[str, str] = {
    "openai": "gpt-4o-mini",
    "gemini": "gemini-2.5-flash",
    "anthropic": "claude-3-5-haiku-latest",
    "ollama": "llama3.2",
}

# Approximate blended USD per 1M tokens for guardrail tracking.
COST_PER_1M_TOKENS: dict[str, tuple[float, float]] = {
    "openai": (0.15, 0.60),
    "gemini": (0.10, 0.40),
    "anthropic": (0.80, 4.00),
    "ollama": (0.0, 0.0),
}


class LLMConfigurationError(RuntimeError):
    """Raised when the selected LLM provider lacks credentials or hits budget caps."""


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float


def _estimate_cost(provider: str, input_tokens: int, output_tokens: int) -> float:
    in_rate, out_rate = COST_PER_1M_TOKENS.get(provider, (0.5, 1.5))
    cost = (input_tokens * in_rate + output_tokens * out_rate) / 1_000_000.0
    return round(cost, 6)


class LLMClient:
    """Unified multi-provider LLM client (OpenAI, Gemini, Anthropic, Ollama)."""

    def __init__(
        self,
        settings_map: dict[str, str],
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_seconds: float = 60.0,
    ) -> None:
        self.settings = settings_map
        self.transport = transport
        self.timeout_seconds = timeout_seconds

    @classmethod
    async def from_db(
        cls,
        db: AsyncSession,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> "LLMClient":
        return cls(await get_decrypted_settings(db), transport=transport)

    def resolve_provider(self, provider: str | None = None) -> str:
        chosen = (provider or self.settings.get("default_llm_provider") or "ollama").strip().lower()
        if chosen not in DEFAULT_MODELS:
            raise LLMConfigurationError(f"Unsupported LLM provider: {chosen}")
        return chosen

    async def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        provider: str | None = None,
        model: str | None = None,
        max_tokens: int = 2048,
        max_cost_usd: float = 0.50,
        temperature: float = 0.3,
    ) -> LLMResponse:
        prov = self.resolve_provider(provider)
        chosen_model = (model or DEFAULT_MODELS[prov]).strip()

        # Pre-flight worst-case budget check before calling paid APIs.
        approx_in_tokens = max(1, (len(prompt) + len(system_prompt)) // 4)
        worst_case_cost = _estimate_cost(prov, approx_in_tokens, max_tokens)
        if prov != "ollama" and worst_case_cost > max_cost_usd:
            raise LLMConfigurationError(
                f"Estimated worst-case cost (${worst_case_cost:.4f}) exceeds cap "
                f"(${max_cost_usd:.4f})"
            )

        client_kwargs: dict = {"timeout": httpx.Timeout(self.timeout_seconds)}
        if self.transport is not None:
            client_kwargs["transport"] = self.transport

        async with httpx.AsyncClient(**client_kwargs) as client:
            if prov == "openai":
                return await self._call_openai(
                    client, chosen_model, system_prompt, prompt, max_tokens, temperature
                )
            if prov == "gemini":
                return await self._call_gemini(
                    client, chosen_model, system_prompt, prompt, max_tokens, temperature
                )
            if prov == "anthropic":
                return await self._call_anthropic(
                    client, chosen_model, system_prompt, prompt, max_tokens, temperature
                )
            return await self._call_ollama(
                client, chosen_model, system_prompt, prompt, max_tokens, temperature
            )

    async def _call_openai(
        self,
        client: httpx.AsyncClient,
        model: str,
        system_prompt: str,
        prompt: str,
        max_tokens: int,
        temperature: float,
    ) -> LLMResponse:
        api_key = self.settings.get("openai_api_key", "").strip()
        if not api_key:
            raise LLMConfigurationError("OpenAI API key non configurata in Settings")

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        resp = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        in_tok = int(usage.get("prompt_tokens", 0))
        out_tok = int(usage.get("completion_tokens", 0))
        return LLMResponse(
            text=text,
            provider="openai",
            model=model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=_estimate_cost("openai", in_tok, out_tok),
        )

    async def _call_gemini(
        self,
        client: httpx.AsyncClient,
        model: str,
        system_prompt: str,
        prompt: str,
        max_tokens: int,
        temperature: float,
    ) -> LLMResponse:
        api_key = self.settings.get("gemini_api_key", "").strip()
        if not api_key:
            raise LLMConfigurationError("Google Gemini API key non configurata in Settings")

        payload: dict = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "maxOutputTokens": max_tokens,
                "temperature": temperature,
            },
        }
        if system_prompt:
            payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}

        resp = await client.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            params={"key": api_key},
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
        candidates = data.get("candidates") or []
        text = ""
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(part.get("text", "") for part in parts)
        usage = data.get("usageMetadata") or {}
        in_tok = int(usage.get("promptTokenCount", 0))
        out_tok = int(usage.get("candidatesTokenCount", 0))
        return LLMResponse(
            text=text,
            provider="gemini",
            model=model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=_estimate_cost("gemini", in_tok, out_tok),
        )

    async def _call_anthropic(
        self,
        client: httpx.AsyncClient,
        model: str,
        system_prompt: str,
        prompt: str,
        max_tokens: int,
        temperature: float,
    ) -> LLMResponse:
        api_key = self.settings.get("anthropic_api_key", "").strip()
        if not api_key:
            raise LLMConfigurationError("Anthropic API key non configurata in Settings")

        payload: dict = {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system_prompt:
            payload["system"] = system_prompt

        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            },
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
        blocks = data.get("content") or []
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        usage = data.get("usage") or {}
        in_tok = int(usage.get("input_tokens", 0))
        out_tok = int(usage.get("output_tokens", 0))
        return LLMResponse(
            text=text,
            provider="anthropic",
            model=model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=_estimate_cost("anthropic", in_tok, out_tok),
        )

    async def _call_ollama(
        self,
        client: httpx.AsyncClient,
        model: str,
        system_prompt: str,
        prompt: str,
        max_tokens: int,
        temperature: float,
    ) -> LLMResponse:
        base_url = (self.settings.get("ollama_base_url") or "http://localhost:11434").rstrip("/")
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        resp = await client.post(
            f"{base_url}/api/chat",
            json={
                "model": model,
                "messages": messages,
                "stream": False,
                "options": {
                    "temperature": temperature,
                    "num_predict": max_tokens,
                },
            },
        )
        resp.raise_for_status()
        data = resp.json()
        text = data.get("message", {}).get("content", "")
        in_tok = int(data.get("prompt_eval_count", 0))
        out_tok = int(data.get("eval_count", 0))
        return LLMResponse(
            text=text,
            provider="ollama",
            model=model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=0.0,
        )
