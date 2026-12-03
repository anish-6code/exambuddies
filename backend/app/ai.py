"""All calls to Claude live here, so prompts and models are easy to find and change."""
import json
import os
import re
from typing import Optional

import anthropic

from .config import SLIDE_MODEL, SUMMARY_MODEL
from .parsing import Unit

# Send raw text straight to the final summary when it's small enough;
# otherwise condense it in batches first (pass 1) so details aren't lost.
DIRECT_LIMIT_CHARS = 40_000
BATCH_CHARS = 25_000

STYLES = {
    "bullets": "clear bullet-point notes grouped under short headings",
    "simple": "a simple explanation in plain language, as a friendly tutor would explain it",
    "story": "a story-style explanation that walks through the ideas in order with an everyday analogy",
    "exam": "an exam answer",
}

MARK_FORMATS = {
    2: "2-mark answer: a precise definition plus one key point or example. No headings.",
    5: "5-mark answer: a one-line introduction, then 4-5 numbered points, each one or two sentences.",
    10: ("10-mark answer: introduction; a described diagram or table if the topic has one "
         "(write 'Diagram:' and describe what to draw); 8-10 numbered points with short explanations; "
         "a one-paragraph conclusion. Use short headings."),
}


class AIError(Exception):
    """A problem the user should see (missing key, refusal, API failure)."""


_client: Optional[anthropic.Anthropic] = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        if not (os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")):
            raise AIError("ANTHROPIC_API_KEY is not set. Add it to backend/.env and restart the server.")
        _client = anthropic.Anthropic()
    return _client


def ask_json(system: str, prompt: str, schema: dict, effort: str = "low") -> dict:
    """Ask for JSON that matches `schema` (guaranteed by structured outputs)."""
    text = _ask(SUMMARY_MODEL, system, prompt, effort,
                output_format={"type": "json_schema", "schema": schema})
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise AIError("The AI returned an unreadable answer. Try again.") from exc


def _ask(model: str, system: str, prompt: str, effort: str, output_format: Optional[dict] = None) -> str:
    output_config: dict = {"effort": effort}
    if output_format:
        output_config["format"] = output_format
    try:
        response = _get_client().beta.messages.create(
            model=model,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config=output_config,
            # If a safety classifier declines, the API retries on a fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError as exc:
        raise AIError("The Anthropic API key was rejected. Check ANTHROPIC_API_KEY in backend/.env.") from exc
    except anthropic.RateLimitError as exc:
        raise AIError("Too many AI requests right now. Wait a minute and try again.") from exc
    except anthropic.APIStatusError as exc:
        raise AIError(f"The AI service returned an error ({exc.status_code}). Try again.") from exc
    except anthropic.APIConnectionError as exc:
        raise AIError("Could not reach the AI service. Check your internet connection.") from exc

    if response.stop_reason == "refusal":
        raise AIError("The AI declined to summarize this content.")
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise AIError("The AI returned an empty answer. Try again.")
    return text


DEPTHS = {
    "quick": "a 5-minute read of about 300 words: the core idea, key terms and one example",
    "standard": "about 700 words covering every important idea in the material",
    "deep": "a thorough explanation of everything in the material, as long as needed",
}

EXPLAIN_SYSTEM = (
    "You are ExamBuddies, a patient tutor helping a student prepare for an exam from their own textbook. "
    "Explain using ONLY the textbook pages given. Each page starts with a marker like [p. 112]; cite pages "
    "in the text as (p. 112) after the facts that come from them, so the student can check the book. "
    "If the pages don't cover something about the topic, say so plainly instead of filling the gap. "
    "Write in Markdown with these sections: ## In one line, ## Explanation, ## Key terms, ## Example, "
    "## Common mistakes. Use simple language and short paragraphs."
)


def ensure_ready() -> None:
    """Raise AIError now (before a stream starts) if the API can't be used."""
    _get_client()


def explain_stream(topic: str, subject: str, pages: list[tuple[int, str]], depth: str):
    """Yield the explanation text as it is written. pages = [(printed_page, text), ...]."""
    material = "\n\n".join(f"[p. {n}]\n{text.strip()}" for n, text in pages if text.strip())
    prompt = (f"Subject: {subject or 'not given'}\nTopic to explain: {topic}\nLength: {DEPTHS[depth]}.\n\n"
              f"<textbook_pages>\n{material}\n</textbook_pages>")
    try:
        with _get_client().beta.messages.stream(
            model=SUMMARY_MODEL,
            max_tokens=64000,
            system=EXPLAIN_SYSTEM,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            for text in stream.text_stream:
                yield text
            final = stream.get_final_message()
    except anthropic.APIError as exc:
        raise AIError("The AI stopped while writing the explanation. Try again.") from exc
    if final.stop_reason == "refusal":
        raise AIError("The AI declined to explain this content.")


def word_count(text: str) -> int:
    return len(re.findall(r"\b[\w'-]+\b", text))


def units_to_text(units: list[Unit], label: str) -> str:
    parts = []
    for u in units:
        if not (u["title"] or u["text"]).strip():
            continue
        head = f"[{label} {u['number']}] {u['title']}".rstrip()
        parts.append(f"{head}\n{u['text']}".strip())
    return "\n\n".join(parts)


def condense(units: list[Unit], label: str) -> str:
    """Pass 1: short notes per slide/page, done in batches."""
    batches: list[list[Unit]] = [[]]
    size = 0
    for u in units:
        n = len(u["title"]) + len(u["text"])
        if batches[-1] and size + n > BATCH_CHARS:
            batches.append([])
            size = 0
        batches[-1].append(u)
        size += n

    system = ("You condense study material. For every item, write 1-2 lines keeping definitions, "
              "formulas, numbers, names and key terms exactly. Skip empty or decorative items.")
    notes = []
    for batch in batches:
        prompt = (f"Condense each {label.lower()} below. Start each line with its marker, "
                  f"e.g. '[{label} 3]'.\n\n{units_to_text(batch, label)}")
        notes.append(_ask(SLIDE_MODEL, system, prompt, effort="low"))
    return "\n".join(notes)


def summarize(units: list[Unit], label: str, words: int, style: str, marks: Optional[int]) -> str:
    raw = units_to_text(units, label)
    source = raw if len(raw) <= DIRECT_LIMIT_CHARS else condense(units, label)

    style_text = STYLES[style]
    if style == "exam":
        style_text += ". Follow this format exactly. " + MARK_FORMATS[marks]

    system = ("You are ExamBuddies, an exam tutor for students. Use only facts from the material given. "
              "Do not add outside facts. Write in Markdown. Do not mention slides or pages by number "
              "unless it helps the student find something.")
    prompt = (f"Write {style_text}.\nLength: about {words} words (stay within 15% of this).\n\n"
              f"<material>\n{source}\n</material>")
    summary = _ask(SUMMARY_MODEL, system, prompt, effort="medium")

    # One retry if the length is far off target.
    count = word_count(summary)
    if abs(count - words) > words * 0.25:
        fix = (f"This summary has {count} words but must be about {words} words. Rewrite it to about "
               f"{words} words, keeping the same format and the most important points.\n\n{summary}")
        summary = _ask(SUMMARY_MODEL, system, fix, effort="low")
    return summary
