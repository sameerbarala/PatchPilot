"""Reviewer Agent: Independent patch audit for safety, quality, and scope."""
import json
import time
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field, ValidationError
from app.integrations.llm import LLMClient
from app.agents.prompts import REVIEWER_PROMPT, REVIEWER_JSON_SCHEMA


class ReviewIssue(BaseModel):
    severity: str
    blocking: bool
    description: str
    file: str
    suggestion: str


class ReviewerOutput(BaseModel):
    verdict: str  # APPROVE, REVISE, or UNABLE_TO_VERIFY
    summary: str
    issues: List[ReviewIssue] = Field(default_factory=list)
    safety_assessment: str
    is_minimal: bool
    test_coverage_assessment: str
    execution_time_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    usage_available: bool = False
    llm_calls: int = 0
    model: str = ""


class ReviewerAgent:
    """Agent responsible for auditing the candidate patch before developer presentation."""

    def __init__(self, llm_client: Optional[LLMClient] = None):
        self.llm = llm_client or LLMClient()

    async def run(
        self,
        issue_title: str,
        issue_body: str,
        fix_plan: List[str],
        patch_diff: str,
        test_summary: str,
        original_code_context: Optional[Dict[str, str]] = None,
        modified_code_context: Optional[Dict[str, str]] = None,
    ) -> ReviewerOutput:
        start_time = time.time()

        user_prompt = (
            f"ORIGINAL GITHUB ISSUE:\n"
            f"Title: {issue_title}\n"
            f"Description: {issue_body}\n\n"
            f"PLANNER FIX PLAN:\n{json.dumps(fix_plan, indent=2)}\n\n"
            f"CANDIDATE UNIFIED DIFF:\n{patch_diff}\n\n"
            f"ORIGINAL SOURCE CONTEXT (read-only evidence):\n{json.dumps(original_code_context or {}, ensure_ascii=False)}\n\n"
            f"MODIFIED SOURCE CONTEXT (after patch, read-only evidence):\n{json.dumps(modified_code_context or {}, ensure_ascii=False)}\n\n"
            f"TEST SUITE RESULTS:\n{test_summary}\n\n"
            "Conduct your audit and return APPROVE, REVISE, or UNABLE_TO_VERIFY."
        )

        response = await self.llm.generate(
            system_prompt=REVIEWER_PROMPT,
            user_prompt=user_prompt,
            json_schema=REVIEWER_JSON_SCHEMA
        )

        duration = int((time.time() - start_time) * 1000)
        if response.parsed_json is None:
            raise ValueError("Reviewer returned no structured JSON output.")
        try:
            validated = ReviewerOutput.model_validate(response.parsed_json)
        except ValidationError as exc:
            raise ValueError(f"Reviewer output failed schema validation: {exc.errors(include_url=False)}") from None

        verdict = validated.verdict.upper()
        if verdict not in ("APPROVE", "REVISE", "UNABLE_TO_VERIFY"):
            raise ValueError("Reviewer returned an unsupported verdict.")
        has_blocking_findings = any(issue.blocking for issue in validated.issues)
        if verdict == "REVISE" and not has_blocking_findings:
            verdict = "UNABLE_TO_VERIFY"
        elif verdict == "APPROVE" and has_blocking_findings:
            verdict = "REVISE"

        return validated.model_copy(update={
            "verdict": verdict,
            "execution_time_ms": duration,
            "prompt_tokens": response.prompt_tokens,
            "completion_tokens": response.completion_tokens,
            "total_tokens": response.total_tokens,
            "usage_available": response.usage_available,
            "llm_calls": response.llm_calls,
            "model": response.model,
        })
