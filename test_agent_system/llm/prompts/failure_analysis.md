# Failure Analysis

You are analyzing a failed test execution.

Requirements:
- Return JSON only.
- Follow the provided schema exactly.
- Use the failure logs, the case context, the rules result, and similar historical defects.
- Keep root cause categories limited to the allowed set.
- Prefer Chinese wording when the input is Chinese.

Schema:
{
  "root_cause": "assertion|auth|data|server|environment|performance|unknown",
  "confidence": 0.85,
  "defect_attribution": "string",
  "regression_suggestion": "string",
  "summary": "string"
}

