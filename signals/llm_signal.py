import json
import os
import re

from groq import Groq

from config import GROQ_MODEL

PROMPT_TEMPLATE = """You are an expert at distinguishing AI-generated text from human-written text.

Analyze the following text and assess how likely it is to be AI-generated.

Strong AI indicators: formulaic phrasing ("it is important to note", "furthermore", "paradigm shift"), hedging language, uniform paragraph structure, lack of personal voice, generic corporate/academic tone, no contractions or casual asides.

Strong human indicators: personal anecdotes, casual tone, contractions, inconsistent style, slang, emotional reactions, specific mundane details.

Be decisive: obvious AI boilerplate should score 0.85-0.95. Obvious casual human writing should score 0.05-0.20. Borderline cases 0.45-0.65.

Respond with ONLY valid JSON in this exact format:
{{"ai_likelihood": <float 0.0 to 1.0>, "reasoning": "<brief explanation>"}}

Where 0.0 = definitely human-written and 1.0 = definitely AI-generated.

Text to analyze:
---
{text}
---"""


def analyze_llm(text: str) -> dict:
    """Signal 1: Groq LLM classification. Returns ai_likelihood 0-1."""
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        return {"llm_score": None, "error": "GROQ_API_KEY not set"}

    client = Groq(api_key=api_key)
    prompt = PROMPT_TEMPLATE.format(text=text[:3000])

    try:
        response = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=256,
        )
        content = response.choices[0].message.content.strip()
        # Extract JSON from response (handle markdown code blocks)
        json_match = re.search(r"\{.*\}", content, re.DOTALL)
        if not json_match:
            return {"llm_score": None, "error": "Failed to parse LLM response"}

        parsed = json.loads(json_match.group())
        score = float(parsed.get("ai_likelihood", 0.5))
        score = max(0.0, min(1.0, score))
        return {"llm_score": score, "reasoning": parsed.get("reasoning", "")}
    except Exception as e:
        return {"llm_score": None, "error": str(e)}
