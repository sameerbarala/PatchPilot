"""Planner Agent: Token-efficient fault localization and fix planning."""
import json
import time
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, ValidationError
from app.integrations.llm import LLMClient
from app.agents.prompts import PLANNER_SYSTEM_PROMPT, PLANNER_JSON_SCHEMA


class SuspectedFile(BaseModel):
    file_path: str
    suspected_functions: List[str]
    confidence: float
    reasoning: str


class PlannerOutput(BaseModel):
    root_cause: str
    suspected_files: List[SuspectedFile]
    fix_plan: List[str]
    required_context: List[str]
    execution_time_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    usage_available: bool = False
    llm_calls: int = 0
    model: str = ""


class PlannerAgent:
    """Agent responsible for triage, fault localization, and plan formulation."""

    def __init__(self, llm_client: Optional[LLMClient] = None):
        self.llm = llm_client or LLMClient()

    async def run(
        self,
        issue_title: str,
        issue_body: str,
        issue_comments: List[str],
        file_tree: str,
        function_summaries: Dict[str, List[str]]
    ) -> PlannerOutput:
        start_time = time.time()

        user_prompt = (
            f"GITHUB ISSUE REPORT:\n"
            f"Title: {issue_title}\n\n"
            f"Description:\n{issue_body}\n\n"
        )
        if issue_comments:
            user_prompt += "User/Maintainer Comments:\n"
            for c in issue_comments:
                user_prompt += f"- {c}\n"
            user_prompt += "\n"

        user_prompt += f"REPOSITORY FILE TREE (Compact):\n{file_tree}\n\n"

        if function_summaries:
            user_prompt += "PYTHON FUNCTION & CLASS SIGNATURES:\n"
            for fpath, funcs in function_summaries.items():
                user_prompt += f"File: {fpath}\n"
                for fn in funcs:
                    user_prompt += f"  {fn}\n"
            user_prompt += "\n"

        user_prompt += "Locate the bug, form a hypothesis, and produce your ranked diagnosis and fix plan."

        response = await self.llm.generate(
            system_prompt=PLANNER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            json_schema=PLANNER_JSON_SCHEMA
        )

        duration = int((time.time() - start_time) * 1000)
        if response.parsed_json is None:
            raise ValueError("Planner returned no structured JSON output.")
        try:
            validated = PlannerOutput.model_validate(response.parsed_json)
        except ValidationError as exc:
            raise ValueError(f"Planner output failed schema validation: {exc.errors(include_url=False)}") from None

        return validated.model_copy(update={
            "execution_time_ms": duration,
            "prompt_tokens": response.prompt_tokens,
            "completion_tokens": response.completion_tokens,
            "total_tokens": response.total_tokens,
            "usage_available": response.usage_available,
            "llm_calls": response.llm_calls,
            "model": response.model,
        })
