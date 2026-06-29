#!/usr/bin/env python3
"""Integration test script — generates evidence for README."""
import json
import urllib.request

BASE = "http://127.0.0.1:5000"

TESTS = {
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
}


def post(path, data):
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())


def get(path):
    with urllib.request.urlopen(f"{BASE}{path}") as resp:
        return json.loads(resp.read())


if __name__ == "__main__":
    results = {}

    print("=== Submit clearly AI ===")
    ai_resp = post("/submit", {"text": TESTS["clearly_ai"], "creator_id": "test-user-1"})
    print(json.dumps(ai_resp, indent=2))
    results["clearly_ai"] = ai_resp
    ai_id = ai_resp["content_id"]

    print("\n=== Submit clearly human ===")
    human_resp = post("/submit", {"text": TESTS["clearly_human"], "creator_id": "test-user-2"})
    print(json.dumps(human_resp, indent=2))
    results["clearly_human"] = human_resp

    print("\n=== Submit borderline formal ===")
    formal_resp = post("/submit", {"text": TESTS["borderline_formal"], "creator_id": "test-user-3"})
    print(json.dumps(formal_resp, indent=2))
    results["borderline_formal"] = formal_resp

    print("\n=== Appeal ===")
    appeal_resp = post("/appeal", {
        "content_id": ai_id,
        "creator_reasoning": "I wrote this myself from personal experience. I am a non-native English speaker and my writing style may appear more formal than typical.",
    })
    print(json.dumps(appeal_resp, indent=2))

    print("\n=== Verify creator ===")
    verify_resp = post("/verify", {
        "creator_id": "verified-user",
        "sample_text": TESTS["clearly_human"],
    })
    print(json.dumps(verify_resp, indent=2))

    print("\n=== Submit with verified badge ===")
    verified_submit = post("/submit", {"text": TESTS["clearly_human"], "creator_id": "verified-user"})
    print(json.dumps(verified_submit, indent=2))

    print("\n=== Metadata submit ===")
    meta_resp = post("/submit", {
        "content_type": "metadata",
        "creator_id": "meta-user",
        "metadata": {
            "title": "Inflation Study",
            "genre": "academic",
            "claimed_word_count": 5000,
            "body_preview": TESTS["borderline_formal"],
        },
    })
    print(json.dumps(meta_resp, indent=2))

    print("\n=== Rate limit test ===")
    codes = []
    for i in range(12):
        req = urllib.request.Request(
            f"{BASE}/submit",
            data=json.dumps({"text": "Rate limit test.", "creator_id": "ratelimit-test"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req) as resp:
                codes.append(resp.status)
        except urllib.error.HTTPError as e:
            codes.append(e.code)
    print("Status codes:", codes)

    print("\n=== Log (first 3 entries) ===")
    log = get("/log")
    print(json.dumps({"entries": log["entries"][:3]}, indent=2))

    with open("test_results.json", "w") as f:
        json.dump({"submissions": results, "rate_limit_codes": codes, "log_sample": log["entries"][:3]}, f, indent=2)
    print("\nSaved test_results.json")
