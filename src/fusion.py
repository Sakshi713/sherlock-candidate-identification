"""
fusion.py

This is the "brain" that combines every weak signal (from signals.py) into one
final confidence score per participant, and explains why.

Design (matches DESIGN.md section 2):
    raw_score   = sum(signal_score * signal_weight) across all signals
    confidence  = sigmoid(raw_score) -> squashed into a clean 0-100% range

Each signal's contribution is kept and returned alongside the final score, so the
system can always explain *why* it reached a conclusion -- not just state a number.
"""

import math


# Importance weight per signal. Higher weight = we trust this clue more.
# These are reasonable starting points based on judgment (see DESIGN.md
# Assumptions) -- in production these could be tuned or learned from real data.
SIGNAL_WEIGHTS = {
    "name_similarity": 1.0,
    "email_match": 2.5,            # very trustworthy when available
    "interviewer_elimination": 2.0, # strong negative signal when it fires
    "speaking_pattern": 1.2,
    "transcript_content": 1.5,
    "screen_share": 0.5,
    "join_timing": 0.4,
}

# Human-readable explanation snippets per signal, used to build the "why" string.
SIGNAL_EXPLANATIONS = {
    "name_similarity": "display name similarity to candidate name",
    "email_match": "login email match with candidate's email",
    "interviewer_elimination": "match against known interviewer list",
    "speaking_pattern": "speaking turn length pattern",
    "transcript_content": "content of what they said (question vs. answer style)",
    "screen_share": "screen sharing activity",
    "join_timing": "meeting join timing",
}


def sigmoid(x: float) -> float:
    """Squashes any real number into a 0-1 range, used to turn raw scores into
    a clean percentage."""
    return 1 / (1 + math.exp(-x))


def compute_confidence(signal_scores: dict) -> dict:
    """
    Takes a dict of {signal_name: score} for ONE participant (scores from
    signals.py, each between -1 and +1) and returns:
        {
            "confidence_percent": float,
            "raw_score": float,
            "contributions": [ {signal, score, weight, weighted_contribution, explanation}, ... ],
            "top_reasons": [ "...", "..." ]   # human-readable, sorted by impact
        }
    """
    raw_score = 0.0
    contributions = []

    for signal_name, score in signal_scores.items():
        weight = SIGNAL_WEIGHTS.get(signal_name, 1.0)
        weighted = score * weight
        raw_score += weighted

        contributions.append({
            "signal": signal_name,
            "score": round(score, 2),
            "weight": weight,
            "weighted_contribution": round(weighted, 2),
            "explanation": SIGNAL_EXPLANATIONS.get(signal_name, signal_name),
        })

    confidence_percent = round(sigmoid(raw_score) * 100, 1)

    # Sort contributions by absolute impact so the biggest reasons show first
    contributions_sorted = sorted(contributions, key=lambda c: abs(c["weighted_contribution"]), reverse=True)

    top_reasons = []
    for c in contributions_sorted[:3]:
        if abs(c["weighted_contribution"]) < 0.05:
            continue  # skip negligible signals in the human-readable summary
        direction = "supports" if c["weighted_contribution"] > 0 else "argues against"
        top_reasons.append(f"{c['explanation']} {direction} this being the candidate "
                            f"(contribution: {c['weighted_contribution']:+.2f})")

    return {
        "confidence_percent": confidence_percent,
        "raw_score": round(raw_score, 2),
        "contributions": contributions_sorted,
        "top_reasons": top_reasons,
    }


def rank_participants(all_participant_signal_scores: dict) -> list:
    """
    Takes signal scores for ALL participants at once:
        { participant_id: {signal_name: score, ...}, ... }
    Returns a ranked list (highest confidence first), each with full explanation,
    so the system can say "Participant X is most likely the candidate, followed
    by Y and Z" rather than just naming one winner in isolation.
    """
    results = []
    for participant_id, signal_scores in all_participant_signal_scores.items():
        result = compute_confidence(signal_scores)
        result["participant_id"] = participant_id
        results.append(result)

    results.sort(key=lambda r: r["confidence_percent"], reverse=True)
    return results
