# Sherlock — Real-Time Interview Candidate Identification

A prototype system that identifies the interview candidate in a live meeting (Zoom / Google
Meet / Microsoft Teams), using multiple weak signals combined into one confidence score that
updates continuously as the meeting progresses.

Built for the Sherlock Internship Challenge.

---

## The Problem

Sherlock's fraud detectors (deepfake detection, voice cloning, behavioral analysis) need to know
which participant in a meeting is the **candidate** — not the interviewer, not a silent observer.
In practice this is surprisingly hard:

- Candidates join with device names ("MacBook Pro"), nicknames, or typos
- Interviewers sometimes enter the wrong candidate name in the calendar invite
- Multiple interviewers or silent observers can be present
- A candidate's display name can change mid-call

No single piece of information reliably answers "who is the candidate?" — so this system
combines several **weak signals** into one confidence score, the same way a detective builds a
case from multiple pieces of evidence rather than trusting one witness.

---

## Architecture

```mermaid
flowchart TD
    A[Meeting Event Stream<br/>join / leave / speaking / transcript / screen share] --> B[Signal Extractors]

    subgraph B[Signal Extractors — src/signals.py]
        B1[Name Similarity]
        B2[Email Match]
        B3[Interviewer Elimination]
        B4[Speaking Pattern]
        B5[Transcript Content]
        B6[Screen Share Activity]
    end

    B --> C[Fusion Engine — src/fusion.py]
    C --> C1[Weighted sum of all signal scores]
    C1 --> C2[Sigmoid → 0-100% confidence]
    C2 --> C3[Ranked explanation: top contributing reasons]

    C3 --> D[Real-Time Engine — src/realtime_engine.py]
    D --> D1[Recomputes confidence after every relevant new event]
    D1 --> E[Live Output: Ranked participants + confidence + 'why']

    F[Calendar Invite / External Metadata<br/>candidate name, email, interviewer list] --> B
```

### Why this design

- **Multiple weak signals, not one rule** — every clue is individually unreliable (a name match
  can be wrong, an email can be missing) but combined, they triangulate reliably. This directly
  answers the challenge's bonus criteria around using multiple weak signals and producing an
  explainable confidence score.
- **Explainability is built in, not bolted on** — the fusion engine keeps every individual
  signal's contribution, so the system can always say *why* it reached a conclusion, not just
  state a number.
- **Real-time by design** — the engine recalculates confidence incrementally as each new event
  arrives, rather than batch-processing the whole meeting at the end. Early in a meeting,
  confidence is naturally low (little evidence yet); it sharpens as more evidence accumulates.

See `DESIGN.md` for the full reasoning behind each signal and the confidence formula.

---

## Repository Structure

```
sherlock-candidate-id/
├── README.md                  <- you are here
├── DESIGN.md                  <- design reasoning: signals, fusion formula, assumptions
├── src/
│   ├── signals.py              <- individual weak-signal calculators
│   ├── fusion.py                <- combines signals into confidence + explanation
│   └── realtime_engine.py       <- replays meeting events, updates confidence live
├── simulated_meeting.json      <- simulated test meeting (since no real Meet/Zoom access)
├── generate_demo_data.py       <- runs the engine over the simulated meeting, saves history
├── demo.html                   <- clickable browser demo, steps through events live
├── test_edge_cases.py          <- stress tests against tricky scenarios (see Evaluation below)
└── demo_history.json           <- generated output consumed by demo.html (auto-generated)
```

---

## Setup & How to Run

**Requirements:** Python 3.8+, no external dependencies (uses only Python's standard library).

### 1. Run the core pipeline test

```bash
cd sherlock-candidate-id
python3 test_edge_cases.py
```

This runs the system against 4 tricky scenarios (wrong candidate name, mid-call rename, multiple
silent observers, no email on record) and prints whether each was correctly identified.

### 2. Generate and view the live demo

```bash
python3 generate_demo_data.py    # (re)generates demo_history.json from simulated_meeting.json
python3 -m http.server 8000      # serves the folder locally
```

Then open **http://localhost:8000/demo.html** in your browser and click **"Next Event"**
repeatedly to watch confidence update live, participant by participant, with explanations.

*(A local server is needed instead of double-clicking the HTML file directly, because the page
loads `demo_history.json` via a fetch request, which browsers block for files opened directly
from disk.)*

### 3. Try your own scenario

Edit `simulated_meeting.json` — add participants, change display names, add transcript lines —
then re-run step 2 above to see how the confidence output changes.

---

## Assumptions

- **No live platform access.** This prototype has no real Zoom/Google Meet/Microsoft Teams
  account or API credentials, so it consumes a **simulated event stream** shaped the same way
  those platforms' real-time APIs would deliver data (participant join/leave, speaking activity,
  speaker-attributed transcript lines, screen share events). In production, this simulated feed
  would be replaced by each platform's real-time webhook/media API, without changing the core
  signal-scoring or fusion logic.
- **Transcript content signal is a stand-in.** `transcript_content_score()` currently uses simple
  keyword matching (e.g., detecting question-like vs. answer-like phrasing) rather than a live
  LLM call, so the pipeline can be tested quickly and deterministically without needing API keys.
  In production this function's body would be replaced with an LLM prompt asking "does this
  sound like someone answering interview questions, or asking them?" — the -1 to +1 output
  contract stays identical, so no other code needs to change.
- **Face/webcam matching is treated as optional.** A candidate reference photo (e.g. from an ATS)
  is not always available, so this signal is designed to be added later without restructuring
  the fusion engine — it would simply be one more weighted signal.
- **Signal weights are judgment-based starting points**, not learned from real historical
  interview data (see `SIGNAL_WEIGHTS` in `src/fusion.py`). With more real data, these weights
  could be tuned or learned automatically — this maps to the challenge's bonus point about
  "continuing to learn as more interview data becomes available."
- **Participant identity is tracked by the platform's stable `participant_id`**, not by display
  name — this is what correctly handles a candidate renaming themselves mid-call (see Evaluation,
  Scenario B).

---

## Evaluation

Full test results and analysis are in **`test_edge_cases.py`** (runnable) — summary below.

| Scenario | Result | Confidence | Notes |
|---|---|---|---|
| Wrong candidate name in calendar invite | ✅ Correct | 98.6% | Email + speaking pattern + transcript content overrode the bad name |
| Candidate renames mid-call | ✅ Correct | 99.3% | Handled via stable `participant_id`, not display name |
| Multiple silent observers | ✅ Correct | 99.3% (runner-up only 51.7%) | Stayed confident despite more "noise" participants |
| No email on record + generic display name | ✅ Correct, but lower confidence | 78.1% | Hardest case — correctly showed *less* certainty with *less* evidence |

**Key finding:** the system's confidence appropriately drops when strong signals (like email
match) are unavailable, rather than staying falsely confident — this is the behavior the
challenge asks for under "gracefully handle uncertainty instead of making incorrect assumptions."

### Known Limitations

- If email is missing **and** speaking pattern/transcript content signals happen to be ambiguous
  (e.g. a very quiet, short-answering candidate), confidence could drop dangerously low or
  possibly favor the wrong participant. This is the system's weakest scenario.
- The transcript content signal is currently keyword-based, not a true LLM judgment — real
  interview dialogue is far more varied than the keyword patterns tested here.
- Signal weights are hand-set, not learned — they represent reasonable starting judgment, not
  data-driven optimization.

### What I'd Improve Next

1. Replace the keyword-based transcript signal with a real LLM call for more nuanced judgment.
2. Add a webcam/face-matching signal when a candidate reference photo is available.
3. Add a "silence penalty" — a participant who never speaks or shares screen by a certain point
   should be actively penalized, not just receive fewer positive signals.
4. Learn signal weights from real historical interview data instead of hand-set values.
5. Add confidence *decay* — if a top pick suddenly stops matching new evidence (e.g. someone
   impersonating the candidate takes over mid-call), confidence should be able to fall, not just
   rise.
