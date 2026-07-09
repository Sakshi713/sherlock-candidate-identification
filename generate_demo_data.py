"""
generate_demo_data.py

Runs the real-time engine over the simulated meeting and saves the full
confidence history to demo_history.json. The demo UI (demo.html) loads this
file and lets you step through it event-by-event, showing confidence bars
update live -- this is what you'll record for your demo video.

Run this whenever you change simulated_meeting.json, then just open demo.html.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))
from realtime_engine import RealtimeCandidateDetector

BASE_DIR = os.path.dirname(__file__)
meeting = json.load(open(os.path.join(BASE_DIR, "simulated_meeting.json")))

# Strip the secret answer-key field before feeding data to the detector --
# the real system must never see who's actually the candidate.
participants_for_engine = [
    {k: v for k, v in p.items() if k != "role_ANSWER_KEY_ONLY"}
    for p in meeting["participants"]
]

detector = RealtimeCandidateDetector(meeting["external_metadata"], participants_for_engine)
history = detector.run(meeting["timeline"])

# Also carry over the display names + answer key so the UI can show names
# and (optionally) reveal whether each guess was correct, for demo purposes.
display_info = {
    p["participant_id"]: {
        "display_name": p["display_name"],
        "actual_role": p.get("role_ANSWER_KEY_ONLY", "unknown"),
    }
    for p in meeting["participants"]
}

output = {
    "display_info": display_info,
    "history": history,
}

with open(os.path.join(BASE_DIR, "demo_history.json"), "w") as f:
    json.dump(output, f, indent=2)

print(f"Wrote demo_history.json with {len(history)} event snapshots.")
