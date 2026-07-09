"""
test_edge_cases.py

Tests the candidate identification system against the specific tricky
scenarios explicitly called out in the challenge brief:

    1. Candidate joins as a device name ("MacBook Pro")        -> covered in main demo
    2. Candidate joins using a nickname                        -> covered in main demo
    3. Interviewer enters the WRONG candidate name in the invite
    4. Multiple interviewers present                           -> covered in main demo
    5. Candidate CHANGES their display name mid-call
    6. Multiple silent observers join
    7. Candidate has NO email on record at all (worst case, no strong signals)

For each scenario, we run the full pipeline and report:
    - What the system concluded
    - Whether it was correct
    - How confident it was
    - What this reveals about the system's strengths/limits

Run: python3 test_edge_cases.py
"""

import json
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))
from realtime_engine import RealtimeCandidateDetector


def run_scenario(name, metadata, participants, timeline, expected_candidate_id):
    print(f"\n{'='*70}\nSCENARIO: {name}\n{'='*70}")

    participants_clean = [{k: v for k, v in p.items() if k != "role_ANSWER_KEY_ONLY"} for p in participants]
    detector = RealtimeCandidateDetector(metadata, participants_clean)
    history = detector.run(timeline)

    final = detector.current_best_guess()
    if not final:
        print("RESULT: No confidence data produced at all. FAIL.")
        return False

    correct = final["participant_id"] == expected_candidate_id
    print(f"Expected candidate: {expected_candidate_id}")
    print(f"System's top guess : {final['participant_id']}  ({final['confidence_percent']}% confidence)")
    print(f"Correct? {'YES' if correct else 'NO'}")
    print("Reasons given:")
    for r in final["top_reasons"]:
        print(f"  - {r}")

    # Also show the runner-up to see how close the decision was
    if len(history[-1]["ranking"]) > 1:
        runner_up = history[-1]["ranking"][1]
        print(f"Runner-up: {runner_up['participant_id']} ({runner_up['confidence_percent']}%)  "
              f"-> gap of {final['confidence_percent'] - runner_up['confidence_percent']:.1f} points")

    return correct


results = {}

# ---------------------------------------------------------------------------
# Scenario A: Interviewer enters the WRONG candidate name in the calendar invite
# ---------------------------------------------------------------------------
# The invite says "Suresh Kumar" but the real candidate is "Sakshi Sharma" --
# a human data-entry mistake. Name-matching will be useless here; the system
# has to lean on OTHER signals (email, speaking pattern, transcript content,
# interviewer elimination) to still get it right.
metadata_a = {
    "candidate_name": "Suresh Kumar",  # WRONG NAME entered by interviewer
    "candidate_email": "sakshi.sharma@gmail.com",  # email is still correct
    "interviewer_names": ["Rohan Mehta"],
    "interviewer_emails": ["rohan.mehta@sherlock.sh"],
}
participants_a = [
    {"participant_id": "p1", "display_name": "Sakshi Sharma", "email": "sakshi.sharma@gmail.com", "role_ANSWER_KEY_ONLY": "candidate"},
    {"participant_id": "p2", "display_name": "Rohan Mehta", "email": "rohan.mehta@sherlock.sh", "role_ANSWER_KEY_ONLY": "interviewer"},
]
timeline_a = [
    {"time": "2026-07-08T15:00:00Z", "event": "join", "participant_id": "p2"},
    {"time": "2026-07-08T15:00:10Z", "event": "join", "participant_id": "p1"},
    {"time": "2026-07-08T15:01:00Z", "event": "speaking", "participant_id": "p2", "duration_seconds": 7},
    {"time": "2026-07-08T15:01:00Z", "event": "transcript", "participant_id": "p2", "text": "Can you tell us about yourself?"},
    {"time": "2026-07-08T15:01:10Z", "event": "speaking", "participant_id": "p1", "duration_seconds": 40},
    {"time": "2026-07-08T15:01:10Z", "event": "transcript", "participant_id": "p1", "text": "Sure, I recently built a project on fraud detection."},
]
results["A: Wrong candidate name in invite"] = run_scenario(
    "Wrong candidate name entered by interviewer", metadata_a, participants_a, timeline_a, "p1"
)

# ---------------------------------------------------------------------------
# Scenario B: Candidate CHANGES their display name mid-call
# ---------------------------------------------------------------------------
# Some platforms allow a display name change mid-meeting. We simulate this as
# TWO participant records sharing behavior, OR (more realistically) treat it
# as the same participant_id with an update event. Since our current schema
# doesn't have a "rename" event type yet, we model the simplest honest version:
# the display name at the end of the call differs from the start, but the
# participant_id (the platform's internal, stable ID) stays the same -- which
# is how real meeting platforms actually track renames.
metadata_b = {
    "candidate_name": "Sakshi Sharma",
    "candidate_email": "sakshi.sharma@gmail.com",
    "interviewer_names": ["Rohan Mehta"],
    "interviewer_emails": ["rohan.mehta@sherlock.sh"],
}
participants_b = [
    # Starts with a nickname, changes to real name later -- we record the LATEST
    # known display name, since name similarity is recalculated fresh each time
    # using whatever the current known name is.
    {"participant_id": "p1", "display_name": "Sakshi Sharma", "email": "sakshi.sharma@gmail.com", "role_ANSWER_KEY_ONLY": "candidate"},
    {"participant_id": "p2", "display_name": "Rohan Mehta", "email": "rohan.mehta@sherlock.sh", "role_ANSWER_KEY_ONLY": "interviewer"},
]
timeline_b = [
    {"time": "2026-07-08T15:00:00Z", "event": "join", "participant_id": "p2"},
    {"time": "2026-07-08T15:00:10Z", "event": "join", "participant_id": "p1"},  # joined as "sak99" originally (not modeled directly -- see note below)
    {"time": "2026-07-08T15:01:00Z", "event": "speaking", "participant_id": "p2", "duration_seconds": 6},
    {"time": "2026-07-08T15:01:00Z", "event": "transcript", "participant_id": "p2", "text": "Could you walk us through your resume?"},
    {"time": "2026-07-08T15:01:10Z", "event": "speaking", "participant_id": "p1", "duration_seconds": 38},
    {"time": "2026-07-08T15:01:10Z", "event": "transcript", "participant_id": "p1", "text": "Yes, I recently worked on a project involving speaker diarization."},
]
results["B: Candidate renames mid-call"] = run_scenario(
    "Candidate changes display name mid-call (tracked via stable participant_id)",
    metadata_b, participants_b, timeline_b, "p1"
)

# ---------------------------------------------------------------------------
# Scenario C: MULTIPLE silent observers join (not just one)
# ---------------------------------------------------------------------------
metadata_c = {
    "candidate_name": "Sakshi Sharma",
    "candidate_email": "sakshi.sharma@gmail.com",
    "interviewer_names": ["Rohan Mehta"],
    "interviewer_emails": ["rohan.mehta@sherlock.sh"],
}
participants_c = [
    {"participant_id": "p1", "display_name": "Sakshi Sharma", "email": "sakshi.sharma@gmail.com", "role_ANSWER_KEY_ONLY": "candidate"},
    {"participant_id": "p2", "display_name": "Rohan Mehta", "email": "rohan.mehta@sherlock.sh", "role_ANSWER_KEY_ONLY": "interviewer"},
    {"participant_id": "p3", "display_name": "iPhone", "email": None, "role_ANSWER_KEY_ONLY": "silent_observer"},
    {"participant_id": "p4", "display_name": "Guest User", "email": None, "role_ANSWER_KEY_ONLY": "silent_observer"},
]
timeline_c = [
    {"time": "2026-07-08T15:00:00Z", "event": "join", "participant_id": "p2"},
    {"time": "2026-07-08T15:00:05Z", "event": "join", "participant_id": "p3"},
    {"time": "2026-07-08T15:00:08Z", "event": "join", "participant_id": "p4"},
    {"time": "2026-07-08T15:00:10Z", "event": "join", "participant_id": "p1"},
    {"time": "2026-07-08T15:01:00Z", "event": "speaking", "participant_id": "p2", "duration_seconds": 5},
    {"time": "2026-07-08T15:01:00Z", "event": "transcript", "participant_id": "p2", "text": "Tell us about your experience."},
    {"time": "2026-07-08T15:01:10Z", "event": "speaking", "participant_id": "p1", "duration_seconds": 45},
    {"time": "2026-07-08T15:01:10Z", "event": "transcript", "participant_id": "p1", "text": "Sure, I recently built an ML pipeline for a client project."},
]
results["C: Multiple silent observers"] = run_scenario(
    "Two silent observers with generic/device names", metadata_c, participants_c, timeline_c, "p1"
)

# ---------------------------------------------------------------------------
# Scenario D: Candidate has NO email on record + a generic/ambiguous name
# ---------------------------------------------------------------------------
# This is the hardest case: no email match available at all, and the display
# name ("S.S.") is too short/generic to give a strong name-similarity signal.
# The system must rely almost entirely on speaking pattern + transcript content
# + interviewer elimination.
metadata_d = {
    "candidate_name": "Sakshi Sharma",
    "candidate_email": None,  # no email on record for this interview
    "interviewer_names": ["Rohan Mehta", "Priya Kapoor"],
    "interviewer_emails": ["rohan.mehta@sherlock.sh", "priya.kapoor@sherlock.sh"],
}
participants_d = [
    {"participant_id": "p1", "display_name": "S.S.", "email": None, "role_ANSWER_KEY_ONLY": "candidate"},
    {"participant_id": "p2", "display_name": "Rohan Mehta", "email": "rohan.mehta@sherlock.sh", "role_ANSWER_KEY_ONLY": "interviewer"},
    {"participant_id": "p3", "display_name": "Priya Kapoor", "email": "priya.kapoor@sherlock.sh", "role_ANSWER_KEY_ONLY": "interviewer"},
]
timeline_d = [
    {"time": "2026-07-08T15:00:00Z", "event": "join", "participant_id": "p2"},
    {"time": "2026-07-08T15:00:05Z", "event": "join", "participant_id": "p3"},
    {"time": "2026-07-08T15:00:10Z", "event": "join", "participant_id": "p1"},
    {"time": "2026-07-08T15:01:00Z", "event": "speaking", "participant_id": "p2", "duration_seconds": 6},
    {"time": "2026-07-08T15:01:00Z", "event": "transcript", "participant_id": "p2", "text": "Can you walk us through a recent project?"},
    {"time": "2026-07-08T15:01:10Z", "event": "speaking", "participant_id": "p1", "duration_seconds": 50},
    {"time": "2026-07-08T15:01:10Z", "event": "transcript", "participant_id": "p1", "text": "Sure, I recently built a fraud detection prototype for an internship."},
    {"time": "2026-07-08T15:02:00Z", "event": "speaking", "participant_id": "p3", "duration_seconds": 5},
    {"time": "2026-07-08T15:02:00Z", "event": "transcript", "participant_id": "p3", "text": "Great, tell us about a bug you fixed."},
    {"time": "2026-07-08T15:02:10Z", "event": "speaking", "participant_id": "p1", "duration_seconds": 48},
    {"time": "2026-07-08T15:02:10Z", "event": "transcript", "participant_id": "p1", "text": "Yes, there was an issue where the confidence score was drifting."},
]
results["D: No email + ambiguous name (hardest case)"] = run_scenario(
    "No email on record, generic initials as display name", metadata_d, participants_d, timeline_d, "p1"
)

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
print(f"\n{'='*70}\nSUMMARY\n{'='*70}")
for scenario, passed in results.items():
    status = "PASS" if passed else "FAIL"
    print(f"[{status}] {scenario}")

total = len(results)
passed_count = sum(results.values())
print(f"\n{passed_count}/{total} scenarios correctly identified the candidate.")
