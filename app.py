import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

import db
from config import RATE_LIMIT_SUBMIT, VERIFY_CONFIDENCE_THRESHOLD
from labels import generate_label
from scoring import compute_confidence
from signals.burstiness import analyze_burstiness
from signals.llm_signal import analyze_llm
from signals.metadata_signal import analyze_metadata
from signals.stylometric import analyze_stylometric

load_dotenv()

app = Flask(__name__)

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)

db.init_db()


def _word_count(text: str) -> int:
    return len(text.split()) if text else 0


def _run_text_pipeline(text: str) -> dict:
    llm_result = analyze_llm(text)
    stylo_result = analyze_stylometric(text)
    burst_result = analyze_burstiness(text)

    return {
        "llm_score": llm_result.get("llm_score"),
        "stylometric_score": stylo_result.get("stylometric_score"),
        "burstiness_score": burst_result.get("burstiness_score"),
        "metadata_score": None,
        "phrase_score": stylo_result.get("phrase_score"),
        "llm_error": llm_result.get("error"),
    }


def _run_metadata_pipeline(metadata: dict) -> dict:
    body_preview = metadata.get("body_preview", "")
    llm_result = analyze_llm(body_preview) if body_preview else {"llm_score": None}
    stylo_result = analyze_stylometric(body_preview) if body_preview else {"stylometric_score": 0.5}
    meta_result = analyze_metadata(metadata)

    return {
        "llm_score": llm_result.get("llm_score"),
        "stylometric_score": stylo_result.get("stylometric_score"),
        "burstiness_score": None,
        "metadata_score": meta_result.get("metadata_score"),
        "llm_error": llm_result.get("error"),
    }


@app.route("/submit", methods=["POST"])
@limiter.limit(RATE_LIMIT_SUBMIT)
def submit():
    data = request.get_json(silent=True) or {}
    creator_id = data.get("creator_id")
    content_type = data.get("content_type", "text")

    if not creator_id:
        return jsonify({"error": "creator_id is required"}), 400

    if content_type == "metadata":
        metadata = data.get("metadata")
        if not metadata or not metadata.get("body_preview"):
            return jsonify({"error": "metadata with body_preview is required for metadata content_type"}), 400
        text = metadata.get("body_preview", "")
        pipeline = _run_metadata_pipeline(metadata)
    else:
        text = data.get("text", "")
        metadata = None
        if not text:
            return jsonify({"error": "text is required"}), 400
        pipeline = _run_text_pipeline(text)

    word_count = _word_count(text)
    result = compute_confidence(
        llm_score=pipeline["llm_score"],
        stylometric_score=pipeline["stylometric_score"],
        burstiness_score=pipeline.get("burstiness_score"),
        metadata_score=pipeline.get("metadata_score"),
        content_type=content_type,
        word_count=word_count,
        phrase_score=pipeline.get("phrase_score"),
    )

    verified = db.is_verified_creator(creator_id)
    label = generate_label(result["attribution"], verified=verified)

    content_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).isoformat()

    record = {
        "content_id": content_id,
        "creator_id": creator_id,
        "text": text,
        "content_type": content_type,
        "metadata": metadata,
        "attribution": result["attribution"],
        "confidence": result["confidence"],
        "status": "classified",
        "llm_score": pipeline["llm_score"],
        "stylometric_score": pipeline["stylometric_score"],
        "burstiness_score": pipeline.get("burstiness_score"),
        "metadata_score": pipeline.get("metadata_score"),
        "label": label,
        "created_at": created_at,
    }
    db.save_content(record)

    audit_data = {
        "attribution": result["attribution"],
        "confidence": result["confidence"],
        "status": "classified",
        "llm_score": pipeline["llm_score"],
        "stylometric_score": pipeline["stylometric_score"],
        "burstiness_score": pipeline.get("burstiness_score"),
        "metadata_score": pipeline.get("metadata_score"),
        "content_type": content_type,
        "adjustments": result.get("adjustments", []),
    }
    if pipeline.get("llm_error"):
        audit_data["llm_error"] = pipeline["llm_error"]

    db.append_audit_log("classification", content_id, creator_id, audit_data)

    return jsonify({
        "content_id": content_id,
        "attribution": result["attribution"],
        "confidence": result["confidence"],
        "label": label,
        "status": "classified",
        "signals": result["signals"],
        "adjustments": result.get("adjustments", []),
    })


@app.route("/appeal", methods=["POST"])
def appeal():
    data = request.get_json(silent=True) or {}
    content_id = data.get("content_id")
    creator_reasoning = data.get("creator_reasoning", "")

    if not content_id:
        return jsonify({"error": "content_id is required"}), 400
    if not creator_reasoning:
        return jsonify({"error": "creator_reasoning is required"}), 400

    content = db.get_content(content_id)
    if not content:
        return jsonify({"error": "content_id not found"}), 404

    db.update_content_status(content_id, "under_review")

    audit_data = {
        "status": "under_review",
        "appeal_reasoning": creator_reasoning,
        "original_attribution": content["attribution"],
        "original_confidence": content["confidence"],
        "llm_score": content["llm_score"],
        "stylometric_score": content["stylometric_score"],
        "burstiness_score": content["burstiness_score"],
        "metadata_score": content["metadata_score"],
    }
    entry = db.append_audit_log("appeal", content_id, content["creator_id"], audit_data)

    return jsonify({
        "message": "Appeal received and is under review",
        "content_id": content_id,
        "status": "under_review",
        "appeal": entry,
    })


@app.route("/log", methods=["GET"])
def get_log():
    limit = request.args.get("limit", 50, type=int)
    entries = db.get_audit_log(limit=limit)
    return jsonify({"entries": entries})


@app.route("/verify", methods=["POST"])
def verify():
    data = request.get_json(silent=True) or {}
    creator_id = data.get("creator_id")
    sample_text = data.get("sample_text", "")

    if not creator_id:
        return jsonify({"error": "creator_id is required"}), 400
    if not sample_text:
        return jsonify({"error": "sample_text is required"}), 400

    pipeline = _run_text_pipeline(sample_text)
    result = compute_confidence(
        llm_score=pipeline["llm_score"],
        stylometric_score=pipeline["stylometric_score"],
        burstiness_score=pipeline.get("burstiness_score"),
        word_count=_word_count(sample_text),
        phrase_score=pipeline.get("phrase_score"),
    )

    if result["confidence"] < VERIFY_CONFIDENCE_THRESHOLD:
        db.verify_creator(creator_id, result["confidence"])
        db.append_audit_log("verification", None, creator_id, {
            "verified": True,
            "sample_confidence": result["confidence"],
            "signals": result["signals"],
        })
        return jsonify({
            "verified": True,
            "creator_id": creator_id,
            "message": "Creator verified as human author",
            "sample_confidence": result["confidence"],
        })

    return jsonify({
        "verified": False,
        "creator_id": creator_id,
        "message": "Sample did not pass verification threshold — production would route to human review",
        "sample_confidence": result["confidence"],
        "threshold": VERIFY_CONFIDENCE_THRESHOLD,
    }), 400


@app.route("/verify/status", methods=["GET"])
def verify_status():
    creator_id = request.args.get("creator_id")
    if not creator_id:
        return jsonify({"error": "creator_id query parameter is required"}), 400

    status = db.get_verification_status(creator_id)
    if status:
        return jsonify({
            "creator_id": creator_id,
            "verified": True,
            "verified_at": status["verified_at"],
            "sample_confidence": status["sample_confidence"],
        })
    return jsonify({"creator_id": creator_id, "verified": False})


@app.route("/dashboard", methods=["GET"])
def dashboard():
    stats = db.get_dashboard_stats()
    return render_template("dashboard.html", stats=stats)


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
