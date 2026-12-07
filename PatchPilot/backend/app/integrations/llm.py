"""LLM integration module supporting Gemini API with structured outputs and token tracking."""
import asyncio
import json
import logging
import random
import re
from typing import Optional, Dict, Any
from pydantic import BaseModel
from app.core.config import settings

logger = logging.getLogger(__name__)


class LLMResponse(BaseModel):
    content: str
    parsed_json: Optional[Dict[str, Any]] = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    model: str = ""
    usage_available: bool = False
    llm_calls: int = 1


class LLMClient:
    """Modular LLM client managing provider calls, structured outputs, and token budgeting."""

    MAX_TRANSIENT_RETRIES = 2
    GENERATION_DEADLINE_SECONDS = 45
    TRANSIENT_STATUS_CODES = {408, 425, 429, 500, 502, 503, 504}

    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name or settings.LLM_MODEL
        self.api_key = settings.GEMINI_API_KEY
        self._client = None
        self._init_client()

    def _init_client(self):
        if self.api_key:
            try:
                from google import genai
                self._client = genai.Client(
                    api_key=self.api_key,
                    http_options=genai.types.HttpOptions(timeout=60_000),
                )
            except Exception as e:
                print(f"[LLMClient] Gemini client initialization failed ({type(e).__name__}).")
                self._client = None

    def is_configured(self) -> bool:
        return bool(self.api_key)

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: Optional[Dict[str, Any]] = None,
        temperature: float = 0.2
    ) -> LLMResponse:
        """Execute an LLM prompt and return structured response with token metrics."""
        deadline = asyncio.timeout(self.GENERATION_DEADLINE_SECONDS)
        try:
            async with deadline:
                return await self._generate(system_prompt, user_prompt, json_schema, temperature)
        except TimeoutError as exc:
            if not deadline.expired():
                raise
            raise RuntimeError(
                f"Gemini did not complete the agent request within {self.GENERATION_DEADLINE_SECONDS} seconds, including retries."
            ) from exc

    async def _generate(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: Optional[Dict[str, Any]],
        temperature: float,
    ) -> LLMResponse:
        if not self._client:
            raise RuntimeError("Gemini is not configured. Set GEMINI_API_KEY before starting an analysis.")
        config: Dict[str, Any] = {"temperature": temperature}
        if json_schema:
            config.update({
                "response_mime_type": "application/json",
                "response_json_schema": json_schema,
            })
        config["system_instruction"] = system_prompt

        call_count = 0
        prompt_tokens = completion_tokens = total_tokens = 0
        usage_available = True
        response_text = ""
        request_prompt = user_prompt
        active_model = self.model_name
        fallback = settings.GEMINI_FALLBACK_MODEL.strip()
        fallback_used = False
        format_attempts = 2 if json_schema else 1
        for format_attempt in range(format_attempts):
            for retry in range(self.MAX_TRANSIENT_RETRIES + 2):
                try:
                    call_count += 1
                    response = await self._client.aio.models.generate_content(
                        model=active_model,
                        contents=request_prompt,
                        config=config,
                    )
                except Exception as exc:
                    code = self._status_code(exc)
                    rate_limited = code == 429
                    unavailable = code == 503 and getattr(exc, "status", None) == "UNAVAILABLE"
                    # Explicit rejections have no generation to account for.
                    # Ambiguous server failures and timeouts still leave usage unknown.
                    if not (rate_limited or unavailable):
                        usage_available = False
                    if retry < self.MAX_TRANSIENT_RETRIES and self._is_transient_error(exc):
                        logger.info("Retrying Gemini after HTTP %s (rejected=%s)", code, rate_limited or unavailable)
                        delay = min(8.0, (2 ** retry) + random.uniform(0, 0.25))
                        await asyncio.sleep(delay)
                        continue
                    if rate_limited:
                        raise RuntimeError(
                            "Gemini rate limit or quota exceeded after retries (HTTP 429). "
                            "Check the project's rate limits and billing in Google AI Studio before retrying."
                        ) from exc
                    if unavailable:
                        if fallback and fallback != active_model and not fallback_used:
                            active_model = fallback
                            fallback_used = True
                            continue
                        raise RuntimeError(
                            f"Gemini is temporarily unavailable (HTTP 503) after retries for {active_model}."
                        ) from exc
                    raise RuntimeError(f"Gemini request failed: {exc}") from exc
                response_text = response.text or ""
                metadata = getattr(response, "usage_metadata", None)
                prompt = getattr(metadata, "prompt_token_count", None)
                completion = getattr(metadata, "candidates_token_count", None)
                total = getattr(metadata, "total_token_count", None)
                if total is None and prompt is not None and completion is not None:
                    total = prompt + completion + (getattr(metadata, "thoughts_token_count", None) or 0)
                    total += getattr(metadata, "tool_use_prompt_token_count", None) or 0
                usage_available = usage_available and total is not None
                if total is None:
                    logger.warning("Gemini response %s omitted a verifiable usage total", call_count)
                prompt_tokens += prompt or 0
                completion_tokens += completion or 0
                total_tokens += total or 0
                break

            parsed_json = self._extract_json(response_text)
            schema_errors = (
                self._validate_json_schema(parsed_json, json_schema)
                if json_schema and parsed_json is not None else
                (["response is not a JSON object"] if json_schema else [])
            )
            if not json_schema or not schema_errors:
                return LLMResponse(
                    content=response_text,
                    parsed_json=parsed_json,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=total_tokens,
                    model=active_model,
                    usage_available=usage_available,
                    llm_calls=call_count,
                )
            if format_attempt == 0:
                request_prompt = (
                    f"{user_prompt}\n\nThe previous response was malformed or truncated. "
                    f"Correct these schema issues: {schema_errors[:8]}. "
                    "Return a complete JSON object matching the provided schema. Do not include markdown."
                )

        raise RuntimeError(
            "Gemini returned malformed or schema-invalid structured output after one correction request."
        )

    @classmethod
    def _is_transient_error(cls, error: Exception) -> bool:
        """Return true only for provider responses that are safe to retry."""
        return cls._status_code(error) in cls.TRANSIENT_STATUS_CODES

    @staticmethod
    def _status_code(error: Exception) -> Optional[int]:
        code = getattr(error, "code", None) or getattr(error, "status_code", None)
        try:
            return int(code)
        except (TypeError, ValueError):
            return None

    def _extract_json(self, text: str) -> Optional[Dict[str, Any]]:
        """Extract and parse JSON object from LLM response text."""
        try:
            # Direct parse
            parsed = json.loads(text.strip())
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            pass

        # Search for markdown code blocks ```json ... ```
        json_block_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if json_block_match:
            try:
                parsed = json.loads(json_block_match.group(1))
                return parsed if isinstance(parsed, dict) else None
            except Exception:
                pass

        # Search for curly braces
        first_brace = text.find("{")
        last_brace = text.rfind("}")
        if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
            try:
                parsed = json.loads(text[first_brace:last_brace + 1])
                return parsed if isinstance(parsed, dict) else None
            except Exception:
                pass

        return None

    @classmethod
    def _validate_json_schema(cls, value: Any, schema: Dict[str, Any], path: str = "$",) -> list[str]:
        """Validate the JSON Schema subset used by PatchPilot's agent contracts."""
        errors = []
        expected = schema.get("type")
        type_matches = {
            "object": lambda v: isinstance(v, dict),
            "array": lambda v: isinstance(v, list),
            "string": lambda v: isinstance(v, str),
            "boolean": lambda v: isinstance(v, bool),
            "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
            "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        }
        if expected in type_matches and not type_matches[expected](value):
            return [f"{path} must be {expected}"]
        if "enum" in schema and value not in schema["enum"]:
            errors.append(f"{path} must be one of {schema['enum']}")
        if isinstance(value, dict):
            for key in schema.get("required", []):
                if key not in value:
                    errors.append(f"{path}.{key} is required")
            for key, child_schema in schema.get("properties", {}).items():
                if key in value:
                    errors.extend(cls._validate_json_schema(value[key], child_schema, f"{path}.{key}"))
        elif isinstance(value, list):
            for index, item in enumerate(value):
                errors.extend(cls._validate_json_schema(item, schema.get("items", {}), f"{path}[{index}]"))
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            if "minimum" in schema and value < schema["minimum"]:
                errors.append(f"{path} must be at least {schema['minimum']}")
            if "maximum" in schema and value > schema["maximum"]:
                errors.append(f"{path} must be at most {schema['maximum']}")
        return errors

