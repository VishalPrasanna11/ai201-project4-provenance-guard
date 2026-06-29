#!/usr/bin/env python3
"""Validate scoring pipeline with spec test inputs (stylometric + burstiness offline)."""
from signals.stylometric import analyze_stylometric
from signals.burstiness import analyze_burstiness
from scoring import compute_confidence

TEST_INPUTS = {
    "clearly_ai": (
        "Artificial intelligence represents a transformative paradigm shift in modern society. "
        "It is important to note that while the benefits of AI are numerous, it is equally "
        "essential to consider the ethical implications. Furthermore, stakeholders across "
        "various sectors must collaborate to ensure responsible deployment."
    ),
    "clearly_human": (
        "ok so i finally tried that new ramen place downtown and honestly? "
        "underwhelming. the broth was fine but they put WAY too much sodium in it and "
        "i was thirsty for like three hours after. my friend got the spicy version and "
        "said it was better. probably won't go back unless someone drags me there"
    ),
    "borderline_formal": (
        "The relationship between monetary policy and asset price inflation has been "
        "extensively studied in the literature. Central banks face a fundamental tension "
        "between their mandate for price stability and the unintended consequences of "
        "prolonged low interest rates on equity and real estate valuations."
    ),
    "borderline_edited_ai": (
        "I've been thinking a lot about remote work lately. There are genuine tradeoffs — "
        "flexibility and no commute on one side, isolation and blurred work-life boundaries "
        "on the other. Studies show productivity varies widely by individual and role type."
    ),
}

# Simulated LLM scores for offline validation when API unavailable
SIMULATED_LLM = {
    "clearly_ai": 0.92,
    "clearly_human": 0.15,
    "borderline_formal": 0.65,
    "borderline_edited_ai": 0.55,
}

if __name__ == "__main__":
    print("Offline scoring validation (simulated LLM scores):\n")
    for name, text in TEST_INPUTS.items():
        stylo = analyze_stylometric(text)
        burst = analyze_burstiness(text)
        llm = SIMULATED_LLM[name]
        result = compute_confidence(
            llm_score=llm,
            stylometric_score=stylo["stylometric_score"],
            burstiness_score=burst["burstiness_score"],
            word_count=len(text.split()),
        )
        print(f"--- {name} ---")
        print(f"  LLM (simulated): {llm}")
        print(f"  Stylometric: {stylo['stylometric_score']}")
        print(f"  Burstiness:  {burst['burstiness_score']}")
        print(f"  Confidence:  {result['confidence']}")
        print(f"  Attribution: {result['attribution']}")
        if result.get("adjustments"):
            print(f"  Adjustments: {result['adjustments']}")
        print()
