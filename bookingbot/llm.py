"""Small Gemini REST client shared by the parser, the prompt lab and the agent."""
import time

import httpx

from .config import settings

RETRY_WAIT = 4  # seconds
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class LLMError(RuntimeError):
    pass


def generate(contents: list, *, system: str | None = None, tools: list | None = None,
             json_output: bool = False, temperature: float = 0, timeout: float = 15,
             retries: int = 1) -> tuple[dict, float]:
    """Call Gemini once. Returns (the model's content object, seconds taken)."""
    if not settings.gemini_api_key:
        raise LLMError("GEMINI_API_KEY is not set")
    body: dict = {"contents": contents, "generationConfig": {"temperature": temperature}}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if tools:
        body["tools"] = [{"functionDeclarations": tools}]
    if json_output:
        body["generationConfig"]["responseMimeType"] = "application/json"
    started = time.perf_counter()
    url = URL.format(model=settings.gemini_model)
    headers = {"x-goog-api-key": settings.gemini_api_key}
    for attempt in range(retries + 1):
        try:
            r = httpx.post(url, headers=headers, timeout=timeout, json=body)
        except httpx.TimeoutException:  # the free tier is sometimes slow; try once more
            r = httpx.post(url, headers=headers, timeout=timeout, json=body)
        # 429 = per-minute limit of the free tier, 503 = model busy: wait and try again
        if r.status_code not in (429, 503) or attempt == retries:
            break
        time.sleep(RETRY_WAIT * (attempt + 1))
    if r.status_code != 200:
        raise LLMError(f"Gemini HTTP {r.status_code}: {r.text[:200]}")
    try:
        content = r.json()["candidates"][0]["content"]
    except (KeyError, IndexError) as e:
        raise LLMError(f"Unexpected Gemini answer: {r.text[:200]}") from e
    content.setdefault("parts", [])
    return content, time.perf_counter() - started


def text_of(content: dict) -> str:
    return "".join(p.get("text", "") for p in content.get("parts", []) if not p.get("thought"))
