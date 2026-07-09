"""
signals.py

Each function below is one "weak signal" — a small piece of evidence about whether a
given participant is the interview candidate. Every function returns a score between
-1 and +1:
    +1  -> strong evidence this person IS the candidate
     0  -> no useful information
    -1  -> strong evidence this person is NOT the candidate

These scores get combined later in fusion.py. Keeping every signal in its own small
function (rather than one giant blob of logic) makes it easy to add new signals later,
test each one separately, and explain exactly which clue contributed how much.
"""

from difflib import SequenceMatcher


def name_similarity_score(display_name: str, candidate_name: str) -> float:
    """
    Compares a participant's display name to the candidate's real name from the
    calendar invite. Uses fuzzy string matching so it can handle nicknames,
    typos, or partial matches -- not just exact matches.
    """
    if not display_name or not candidate_name:
        return 0.0

    display_name = display_name.lower().strip()
    candidate_name = candidate_name.lower().strip()

    # Exact match -> maximum confidence from this signal alone
    if display_name == candidate_name:
        return 1.0

    # Fuzzy similarity ratio between 0 and 1, rescaled into a -1..+1 range
    similarity = SequenceMatcher(None, display_name, candidate_name).ratio()

    # A device-like name (e.g. "MacBook Pro", "iPhone", "Windows PC") almost never
    # matches a real person's name well, so low similarity is actually a small
    # negative signal, not just "no information."
    if similarity < 0.3:
        return -0.2

    # Partial/nickname-like match -> mild positive signal, not full confidence,
    # since a real interviewer could coincidentally have a similar-sounding name.
    return round((similarity - 0.3) / 0.7, 2)  # rescale 0.3-1.0 range into 0-1


def email_match_score(participant_email: str, candidate_email: str) -> float:
    """
    If the participant's login email matches the candidate's email from the
    calendar invite, this is very strong evidence -- emails are much harder to
    fake or duplicate than display names.
    """
    if not participant_email or not candidate_email:
        return 0.0  # missing info -> no evidence either way, not a penalty

    return 1.0 if participant_email.lower() == candidate_email.lower() else -0.3


def interviewer_elimination_score(participant_email: str, participant_name: str,
                                    interviewer_emails: list, interviewer_names: list) -> float:
    """
    If a participant matches someone on the known interviewer list (from the
    calendar invite), that's strong evidence they are NOT the candidate.
    This works as a process-of-elimination signal.
    """
    if participant_email and interviewer_emails:
        if participant_email.lower() in [e.lower() for e in interviewer_emails]:
            return -1.0

    if participant_name and interviewer_names:
        for name in interviewer_names:
            if SequenceMatcher(None, participant_name.lower(), name.lower()).ratio() > 0.8:
                return -1.0

    return 0.0


def speaking_pattern_score(turns: list) -> float:
    """
    Looks at a participant's speaking turns (list of durations in seconds).
    Candidates tend to give fewer, LONGER answers (since they're answering
    open-ended questions), while interviewers tend to speak in more frequent,
    SHORTER turns (since they're mostly asking short questions).
    """
    if not turns:
        return 0.0

    avg_turn_length = sum(turns) / len(turns)

    # These thresholds are rough starting points based on typical interview
    # dynamics, not learned from real data yet (see assumptions in DESIGN.md).
    if avg_turn_length >= 30:
        return 0.6      # long average answers -> looks like a candidate
    elif avg_turn_length <= 10:
        return -0.3     # short frequent turns -> looks more like an interviewer
    else:
        return 0.1       # ambiguous middle ground -> weak positive, stays uncertain


def transcript_content_score(transcript_lines: list) -> float:
    """
    In the full system, this would send the participant's transcript lines to
    an LLM and ask: "Does this sound like someone ANSWERING interview questions,
    or ASKING them?" For this prototype, we use a simple keyword-based stand-in
    so the signal can be tested without needing a live LLM API call every time.

    (In production: replace this function body with an LLM call, keeping the
    same -1 to +1 output contract so nothing else in the pipeline needs to change.)
    """
    if not transcript_lines:
        return 0.0

    question_markers = ["can you", "could you", "tell us", "walk us through", "?"]
    answer_markers = ["i built", "i recently", "i worked on", "sure!", "yes,", "there was"]

    question_hits = sum(1 for line in transcript_lines
                         for marker in question_markers if marker in line.lower())
    answer_hits = sum(1 for line in transcript_lines
                       for marker in answer_markers if marker in line.lower())

    if answer_hits > question_hits:
        return 0.5
    elif question_hits > answer_hits:
        return -0.5
    return 0.0


def screen_share_score(did_share_screen: bool) -> float:
    """
    A soft positive signal: in technical interviews, it's often the candidate
    who is asked to share their screen (e.g. to walk through code).
    """
    return 0.2 if did_share_screen else 0.0


def join_timing_score(join_time, scheduled_start_time, is_known_recurring_account: bool = False) -> float:
    """
    Candidates typically join right around the scheduled interview start time
    from an account the system has never seen before. Recurring/known company
    accounts (e.g. interviewers who show up in many past interviews) are less
    likely to be the candidate.
    """
    if is_known_recurring_account:
        return -0.4

    time_diff_seconds = abs((join_time - scheduled_start_time).total_seconds())

    if time_diff_seconds <= 300:  # within 5 minutes of scheduled start
        return 0.2
    return 0.0
