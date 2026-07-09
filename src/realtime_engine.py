"""
realtime_engine.py

This is the "live" version of what we tested in Step 4. Instead of computing all
signals once at the very end, this class processes meeting events ONE AT A TIME,
in the order they happen, and recalculates confidence after each relevant event --
exactly like a real live interview, where you learn more as time goes on.

This is what makes the system satisfy the challenge's requirement:
"Continuously update confidence during the interview."
"""

from datetime import datetime
from signals import (
    name_similarity_score,
    email_match_score,
    interviewer_elimination_score,
    speaking_pattern_score,
    transcript_content_score,
    screen_share_score,
)
from fusion import rank_participants


class RealtimeCandidateDetector:
    def __init__(self, external_metadata: dict, participants: list):
        """
        external_metadata: the calendar invite info (candidate name/email, interviewer list)
        participants: the initial participant list (display name, email, etc.)
                      NOTE: does NOT include the secret answer-key "role" field --
                      the real detector must never see that.
        """
        self.metadata = external_metadata

        # Per-participant running state, built up as events arrive
        self.participants = {p["participant_id"]: p for p in participants}
        self.turns = {pid: [] for pid in self.participants}
        self.transcript_lines = {pid: [] for pid in self.participants}
        self.screen_shared = {pid: False for pid in self.participants}
        self.has_spoken = {pid: False for pid in self.participants}

        # History of confidence snapshots over time, so we can show a graph/log
        # of how confidence evolved -- useful for both the demo and evaluation.
        self.history = []

    def _current_signal_scores(self) -> dict:
        """Recomputes every signal for every known participant using whatever
        information has arrived so far."""
        all_scores = {}
        for pid, p in self.participants.items():
            all_scores[pid] = {
                "name_similarity": name_similarity_score(p["display_name"], self.metadata["candidate_name"]),
                "email_match": email_match_score(p.get("email"), self.metadata["candidate_email"]),
                "interviewer_elimination": interviewer_elimination_score(
                    p.get("email"), p["display_name"],
                    self.metadata.get("interviewer_emails", []),
                    self.metadata.get("interviewer_names", []),
                ),
                "speaking_pattern": speaking_pattern_score(self.turns[pid]),
                "transcript_content": transcript_content_score(self.transcript_lines[pid]),
                "screen_share": screen_share_score(self.screen_shared[pid]),
            }
        return all_scores

    def process_event(self, event: dict):
        """
        Feed one event from the meeting timeline into the engine. Updates
        internal state, recomputes confidence for all participants, and stores
        a snapshot in self.history.

        Only certain event types actually change any signal (e.g. a plain
        'join' event doesn't add new evidence beyond what we already knew about
        that participant), so we skip recalculation for those to save work --
        exactly what a real production system would do to stay efficient at scale.
        """
        pid = event.get("participant_id")
        event_type = event["event"]
        signal_changed = False

        if event_type == "speaking" and pid in self.turns:
            self.turns[pid].append(event["duration_seconds"])
            self.has_spoken[pid] = True
            signal_changed = True

        elif event_type == "transcript" and pid in self.transcript_lines:
            self.transcript_lines[pid].append(event["text"])
            signal_changed = True

        elif event_type == "screen_share_start" and pid in self.screen_shared:
            self.screen_shared[pid] = True
            signal_changed = True

        elif event_type in ("join", "leave", "screen_share_end"):
            # These don't add new scoring evidence in this prototype, but are
            # still logged in history for a complete timeline in the demo.
            signal_changed = False

        if signal_changed:
            scores = self._current_signal_scores()
            ranked = rank_participants(scores)
        else:
            ranked = self.history[-1]["ranking"] if self.history else []

        snapshot = {
            "time": event["time"],
            "triggering_event": event_type,
            "triggering_participant": pid,
            "ranking": ranked,
        }
        self.history.append(snapshot)
        return snapshot

    def run(self, timeline: list):
        """Processes a full list of events in order and returns the full history."""
        for event in sorted(timeline, key=lambda e: e["time"]):
            self.process_event(event)
        return self.history

    def current_best_guess(self):
        """Returns the system's current top pick + confidence + reasons, based
        on the latest snapshot -- this is what you'd show live on screen."""
        if not self.history:
            return None
        latest_ranking = self.history[-1]["ranking"]
        if not latest_ranking:
            return None
        return latest_ranking[0]
