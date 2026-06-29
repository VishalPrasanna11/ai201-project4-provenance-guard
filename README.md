# Provenance Guard

A backend system for creative sharing platforms to classify submitted content as human-written or AI-generated, score confidence in that classification, surface transparency labels to readers, and handle appeals from misclassified creators.

**Stack:** Flask, Groq (llama-3.3-70b-versatile), Flask-Limiter, SQLite

## Quick Start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add your GROQ_API_KEY
python app.py
```

Server runs at `http://127.0.0.1:5000`.

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/submit` | POST | Classify text or metadata content |
| `/appeal` | POST | Contest a classification |
| `/log` | GET | View structured audit log |
| `/verify` | POST | Earn verified-human certificate (stretch) |
| `/verify/status` | GET | Check verification status (stretch) |
| `/dashboard` | GET | Analytics dashboard (stretch) |

---

## Architecture Overview

When a creator submits content via `POST /submit`, the request passes through these components in order:

1. **Rate limiter** — Flask-Limiter checks per-IP submission quota before any processing.
2. **Content router** — Routes to text pipeline (`content_type: "text"`) or metadata pipeline (`content_type: "metadata"`).
3. **Detection signals** — Three independent signals each produce a 0–1 score:
   - Groq LLM (semantic/stylistic assessment)
   - Stylometric heuristics (structural statistics + AI phrase detection)
   - Burstiness (sentence-length variance) or metadata consistency (metadata mode)
4. **Confidence scorer** — Weighted ensemble combines signals; disagreement cap and short-text guard adjust toward uncertainty.
5. **Label generator** — Maps confidence band to plain-language transparency label; verified creators get certificate badge.
6. **Audit log** — Structured SQLite entry records all scores, attribution, and timestamp.
7. **Response** — JSON with `content_id`, attribution, confidence, label, and individual signal scores.

**Appeal flow:** Creator sends `content_id` + reasoning to `POST /appeal`. System validates ID, sets status to `under_review`, and appends appeal record to audit log alongside original classification.

See [planning.md](planning.md) for the full architecture diagram and design rationale.

---

## Detection Signals

### Signal 1: Groq LLM Classification

**Measures:** Semantic coherence, formulaic phrasing, hedging language, uniform structure, lack of personal voice.

**Why chosen:** Captures holistic "feel" of AI vs. human writing that statistical methods miss. Uses the same Groq account from prior course projects.

**Blind spot:** Polished human academic or professional writing can read as AI-like because both share formal structure.

### Signal 2: Stylometric Heuristics

**Measures:** Sentence-length coefficient of variation, type-token ratio, AI transition phrase density ("furthermore", "it is important to note"), average word length, casual marker detection.

**Why chosen:** Genuinely independent from semantic analysis — captures structural properties computable in pure Python with no external API.

**Blind spot:** Intentionally minimalist prose or poetry with repetition can score as AI-like due to uniform structure.

### Signal 3: Burstiness

**Measures:** Variance in sentence lengths relative to mean (std_dev / mean). Low burstiness indicates uniform sentence structure typical of AI.

**Why chosen:** Complements stylometrics with a single interpretable metric; AI text tends toward sentences of similar length while human writing "bursts" between short and long sentences.

**Blind spot:** Deliberately rhythmic or repetitive human text (chants, experimental poetry) may show low burstiness.

### Signal 4: Metadata Consistency (multi-modal stretch)

**Measures:** Claimed word count vs. body preview length, genre-appropriate vocabulary complexity, title-body keyword overlap.

**Why chosen:** Enables a second content type beyond raw text; catches suspicious metadata inflation.

**Blind spot:** Honest typos in metadata entry can trigger false flags.

---

## Confidence Scoring

### Combination formula

**Text mode:**
```
confidence = 0.60 × llm_score + 0.28 × stylometric_score + 0.12 × burstiness_score
```

**Metadata mode:**
```
confidence = 0.40 × llm_score + 0.35 × stylometric_score + 0.25 × metadata_score
```

### Thresholds

| Range | Attribution | Label variant |
|-------|-------------|---------------|
| ≥ 0.75 | `likely_ai` | High-confidence AI |
| 0.40 – 0.74 | `uncertain` | Uncertain |
| < 0.40 | `likely_human` | High-confidence human |

### False-positive asymmetry

When structural signals (stylometric < 0.35 AND burstiness < 0.35) disagree with a high LLM score (> 0.70), confidence is capped at 0.72 to prevent labeling polished human writing as AI without structural agreement.

### Validation examples

Two submissions with noticeably different confidence scores:

**High-confidence AI** (formal AI boilerplate):
```json
{
  "attribution": "likely_ai",
  "confidence": 0.8472,
  "signals": {
    "llm_score": 0.92,
    "stylometric_score": 0.5953,
    "burstiness_score": 0.0709
  },
  "adjustments": ["AI phrase agreement boost (+0.12)"]
}
```

**High-confidence human** (casual personal writing):
```json
{
  "attribution": "likely_human",
  "confidence": 0.0587,
  "signals": {
    "llm_score": 0.05,
    "stylometric_score": 0.1025,
    "burstiness_score": 0.0
  }
}
```

**Borderline formal human writing** lands in the uncertain band (confidence 0.6499) rather than being falsely labeled AI — demonstrating that 0.60 produces a meaningfully different label than 0.85.

---

## Transparency Labels

Exact text displayed for each variant:

| Variant | Condition | Label text |
|---------|-----------|------------|
| **High-confidence AI** | confidence ≥ 0.75 | "This piece shows strong patterns consistent with AI-generated writing. Our analysis is highly confident in this assessment. If you believe this is incorrect, you can submit an appeal." |
| **Uncertain** | 0.40 ≤ confidence < 0.75 | "We couldn't determine with confidence whether this was written by a person or generated by AI. The writing has mixed characteristics. Creators can appeal if they'd like a human review." |
| **High-confidence human** | confidence < 0.40 | "This piece reads as likely human-written based on our analysis. No detection method is perfect — this is an assessment, not a guarantee." |

**Certificate badge** (appended for verified creators):
> ✓ Verified Human Creator — this author completed an additional authenticity check.

---

## Rate Limiting

**Limits:** `10 per minute; 100 per day` on `POST /submit`

**Reasoning:**
- **10/minute** — A writer submitting drafts might send 3–5 pieces in quick succession; 10 allows that while blocking scripted floods (an adversary sending hundreds of requests per minute to probe the classifier or exhaust API quota).
- **100/day** — Generous for legitimate creators (roughly one submission every 15 minutes over a full day) but expensive for bulk adversarial probing.

**Evidence** — 12 rapid requests after 5 prior submissions in the same minute window:

```
200 200 200 200 200 429 429 429 429 429 429 429
```

On a fresh server with no prior submissions, the first 10 return `200` and requests 11–12 return `429`, matching the spec test.

---

## Audit Log

Structured entries via `GET /log`. Sample entries:

**Classification (likely AI):**
```json
{
  "event_type": "classification",
  "content_id": "1e626bd4-b690-444a-94e7-924c8dd9f7e3",
  "creator_id": "test-user-1",
  "timestamp": "2026-06-29T02:51:29.289882+00:00",
  "attribution": "likely_ai",
  "confidence": 0.8472,
  "status": "classified",
  "llm_score": 0.92,
  "stylometric_score": 0.5953,
  "burstiness_score": 0.0709,
  "content_type": "text",
  "adjustments": ["AI phrase agreement boost (+0.12)"]
}
```

**Classification (likely human):**
```json
{
  "event_type": "classification",
  "content_id": "2bc75d5d-daeb-479d-8ac5-d24ab1293322",
  "creator_id": "test-user-2",
  "timestamp": "2026-06-29T02:51:29.289882+00:00",
  "attribution": "likely_human",
  "confidence": 0.0587,
  "status": "classified",
  "llm_score": 0.05,
  "stylometric_score": 0.1025,
  "burstiness_score": 0.0,
  "content_type": "text"
}
```

**Appeal:**
```json
{
  "event_type": "appeal",
  "content_id": "1e626bd4-b690-444a-94e7-924c8dd9f7e3",
  "creator_id": "test-user-1",
  "timestamp": "2026-06-29T02:51:29.289882+00:00",
  "status": "under_review",
  "appeal_reasoning": "I wrote this myself from personal experience. I am a non-native English speaker and my writing style may appear more formal than typical.",
  "original_attribution": "likely_ai",
  "original_confidence": 0.8472,
  "llm_score": 0.92,
  "stylometric_score": 0.5953,
  "burstiness_score": 0.0709
}
```

---

## Known Limitations

**Formal academic human prose** is the most likely misfire scenario. A literature review or policy brief may score mid-high on the LLM signal (0.85–0.90) because polished, structured academic writing shares surface features with AI output. The disagreement cap mitigates this by pulling confidence into the `uncertain` band when structural signals (stylometrics, burstiness) don't agree — but a false positive at high confidence remains possible when AI phrase patterns coincidentally appear in human formal writing. This is why the appeal workflow exists and why false positives are treated as worse than false negatives in the scoring design.

---

## Spec Reflection

**How the spec helped:** Writing the three label variants and confidence thresholds in `planning.md` before coding prevented a common trap — implementing a binary 0.5 flip and then retrofitting uncertainty language. The spec's false-positive hint directly shaped the disagreement cap in `scoring.py`.

**Where implementation diverged:** Initial stylometric calibration scored clearly AI boilerplate as human-like because sentence-length variance was higher than expected in short formal paragraphs. I added AI phrase detection and reweighted the ensemble (0.60 LLM / 0.28 stylometric / 0.12 burstiness) plus an agreement boost when LLM and phrase detection align. This wasn't in the original plan but was necessary to produce meaningful score separation on the spec's test inputs.

---

## AI Usage

1. **Flask app skeleton and signal modules** — Directed AI to generate `app.py`, `db.py`, and `signals/llm_signal.py` from the planning.md detection signals section and architecture diagram. Revised the LLM prompt to be more decisive (asking for 0.85+ on obvious AI boilerplate) after initial scores were too conservative (0.8 for clear AI text).

2. **Stylometric calibration** — AI-generated initial TTR-based scoring inverted results (high-TTR AI text scored as human). I overrode the formula entirely, adding AI phrase density detection, casual marker detection, and average word length as additional metrics. The final `stylometric.py` is substantially different from the AI's first draft.

---

## Stretch Features

### Ensemble Detection (3+ signals)
Three text signals with documented weights (60/28/12) plus disagreement cap. Metadata mode uses a fourth signal. See Confidence Scoring section above.

### Provenance Certificate
- `POST /verify` with `{ "creator_id", "sample_text" }` — runs full pipeline on a personal writing sample; if confidence < 0.35, creator is marked verified.
- `GET /verify/status?creator_id=...` — returns verification status.
- Verified creators receive certificate badge appended to transparency label on subsequent `/submit` calls.
- Production note: real deployment would add human review; here we simulate with pipeline threshold.

### Analytics Dashboard
`GET /dashboard` serves an HTML page showing:
1. Detection pattern breakdown (likely_ai / uncertain / likely_human counts)
2. Appeal rate (appeals ÷ total submissions)
3. Signal disagreement rate (% submissions where max signal − min signal > 0.4)

### Multi-Modal Support
`POST /submit` accepts `content_type: "metadata"` with a `metadata` object containing `title`, `genre`, `claimed_word_count`, and `body_preview`. Runs LLM + stylometric on preview text plus metadata consistency signal.

---

## Portfolio Walkthrough

**Video:** [Provenance Guard Demo (Loom)](https://www.loom.com/share/c5471b72398f4bccb612dc03726762fe)

The walkthrough covers:

1. Start server (`python app.py`)
2. Submit clearly AI text → show high-confidence label and scores
3. Submit casual human text → show low confidence and different label
4. File an appeal on the AI submission → show `under_review` status in `/log`
5. Verify a creator via `POST /verify` → submit again and show certificate badge
6. Open `/dashboard` → walk through detection patterns and appeal rate
7. Run rate limit test (12 rapid curls) → show 429 responses

---

## Testing

```bash
# Submit content
curl -s -X POST http://127.0.0.1:5000/submit \
  -H "Content-Type: application/json" \
  -d '{"text": "Your text here.", "creator_id": "user-1"}' | python -m json.tool

# File appeal
curl -s -X POST http://127.0.0.1:5000/appeal \
  -H "Content-Type: application/json" \
  -d '{"content_id": "PASTE-ID", "creator_reasoning": "I wrote this myself."}' | python -m json.tool

# View audit log
curl -s http://127.0.0.1:5000/log | python -m json.tool

# Run full integration test suite
python run_tests.py
```
