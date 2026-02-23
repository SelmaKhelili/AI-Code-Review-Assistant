"""
reviewer.py — AI code review engine
Uses structured JSON output to extract:
- issues: bugs, security holes, performance problems, code smells
- summary: overall assessment
- score: 0-100 quality score
- fixed_code: corrected version of the code
"""
import os
import json
from groq import Groq

client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

REVIEW_SYSTEM = """You are an elite code reviewer with 20 years of experience across all major languages and systems. You have deep expertise in security, performance, and software architecture.

Your job is to review code and return a JSON object with this exact structure:
{
  "score": <integer 0-100, overall code quality>,
  "summary": "<2-3 sentence overall assessment>",
  "language": "<detected programming language>",
  "issues": [
    {
      "id": <integer, starting from 1>,
      "severity": "<critical|high|medium|low|info>",
      "category": "<bug|security|performance|style|maintainability|logic>",
      "line": <integer or null if not applicable>,
      "title": "<short issue title>",
      "description": "<clear explanation of the problem>",
      "fix": "<specific fix explanation>",
      "fixed_code": "<corrected code snippet, just the relevant part>"
    }
  ],
  "fixed_code": "<complete corrected version of the entire code>",
  "positives": ["<thing done well>", "<another positive>"]
}

Severity definitions:
- critical: will crash, data loss, or severe security vulnerability
- high: likely bugs or significant security risks
- medium: performance issues or bad practices
- low: style issues, minor improvements
- info: suggestions, best practices

Be thorough but fair. Always find at least one positive.
Return ONLY the JSON object, no markdown, no preamble."""

CHAT_SYSTEM = """You are an elite code reviewer assistant. You have already reviewed the user's code and provided a detailed analysis. Now the user wants to discuss the review or ask followup questions.

You have full context of:
1. The original code
2. Your previous review findings

Be specific, reference line numbers and issue IDs when relevant.
Keep answers concise and technical. Format code snippets with markdown code blocks."""


def detect_language(filename: str | None, code: str) -> str:
    if filename:
        ext_map = {
            '.py': 'Python', '.js': 'JavaScript', '.ts': 'TypeScript',
            '.jsx': 'React/JSX', '.tsx': 'React/TSX', '.java': 'Java',
            '.cpp': 'C++', '.c': 'C', '.cs': 'C#', '.go': 'Go',
            '.rs': 'Rust', '.rb': 'Ruby', '.php': 'PHP', '.swift': 'Swift',
            '.kt': 'Kotlin', '.sql': 'SQL', '.sh': 'Bash', '.r': 'R',
        }
        for ext, lang in ext_map.items():
            if filename.lower().endswith(ext):
                return lang
    return "Auto-detect"


async def review_code(code: str, filename: str | None = None) -> dict:
    language = detect_language(filename, code)
    lang_hint = f"Language: {language}\n" if language != "Auto-detect" else ""

    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": REVIEW_SYSTEM},
            {"role": "user", "content": f"{lang_hint}Review this code:\n\n```\n{code}\n```"}
        ],
        temperature=0.2,
        max_tokens=4096,
        response_format={"type": "json_object"},
    )

    raw = response.choices[0].message.content.strip()

    # Strip markdown fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    try:
        result = json.loads(raw)
    except json.JSONDecodeError:
        # Try extracting JSON object from anywhere in the response
        start = raw.find("{")
        end = raw.rfind("}") + 1
        if start != -1 and end > start:
            try:
                result = json.loads(raw[start:end])
            except json.JSONDecodeError:
                result = {
                    "score": 50,
                    "summary": "Review completed but response formatting failed. Raw output below.",
                    "language": language,
                    "issues": [],
                    "fixed_code": code,
                    "positives": [],
                    "raw": raw,
                }
        else:
            result = {
                "score": 50,
                "summary": "Review completed but response formatting failed.",
                "language": language,
                "issues": [],
                "fixed_code": code,
                "positives": [],
                "raw": raw,
            }

    return result


async def chat_about_code(code: str, review: dict, history: list[dict], question: str) -> str:
    context = f"""Here is the code that was reviewed:

```
{code}
```

Here is the review that was generated:
- Score: {review.get('score')}/100
- Summary: {review.get('summary')}
- Issues found: {len(review.get('issues', []))}
{chr(10).join([f"  - [{i['severity'].upper()}] {i['title']}" for i in review.get('issues', [])])}
"""

    messages = [
        {"role": "system", "content": CHAT_SYSTEM},
        {"role": "system", "content": context},
        *history[-6:],
        {"role": "user", "content": question},
    ]

    stream = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=messages,
        temperature=0.3,
        max_tokens=1024,
        stream=True,
    )

    full = ""
    for chunk in stream:
        delta = chunk.choices[0].delta.content
        if delta:
            full += delta
    return full