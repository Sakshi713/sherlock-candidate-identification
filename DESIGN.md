# Sherlock — Candidate Identification System: Design Document

## 1. What clues (signals) will I use?

No single piece of information can reliably tell us who the candidate is — display names can be
wrong, nicknames, or just "MacBook Pro." So the system looks at many small clues together, the
same way a detective builds a case from several pieces of weak evidence rather than one perfect
witness. Below is every clue I'll use, mapped from the "Available Information" the challenge gives us.

| Signal | What it tells us | Why it's useful |
|---|---|---|
| **Name similarity** | Compare each participant's display name to the candidate's name from the calendar invite | Handles common cases (exact match) and fuzzy cases (nicknames, typos, "MacBook Pro") using fuzzy string matching |
| **Email match** | If a participant's login email matches the candidate's email from the invite | Very strong positive signal when available — emails are much harder to fake than display names |
| **Interviewer elimination** | The calendar invite lists interviewer names/emails | Anyone who matches the interviewer list is very likely NOT the candidate — this is a strong *negative* signal that indirectly boosts confidence in everyone else |
| **Speaking pattern** | Total speaking time and turn length per participant | Candidates usually speak in longer, less frequent turns (answering questions); interviewers speak in short, frequent turns (asking questions) |
| **Transcript content** | Speaker-attributed transcript text | An LLM can judge whether a speaker's dialogue sounds like someone *answering* interview questions vs. *asking* them |
| **Turn-taking order** | Who responds after whom | Candidates typically speak *after* a question is asked, rather than initiating new topics |
| **Join timing** | When each participant joined relative to the scheduled interview start time | Candidates often join right around the scheduled time from an unfamiliar/new account; recurring interviewers may join from known company accounts |
| **Screen share activity** | Whether a participant shares their screen | In technical interviews, it's often the candidate who is asked to share their screen — a soft positive clue |
| **Webcam presence (optional/stretch)** | Whether webcam is on, and if a candidate photo exists, whether the face matches | Strong positive signal if available, but frequently missing, so treated as optional bonus evidence, not a requirement |

## 2. How will I combine these clues into one confidence score?

Each signal above will output a small score between **-1 and +1** for each participant:
- **+1** = strong evidence this person IS the candidate
- **0** = no useful information either way
- **-1** = strong evidence this person is NOT the candidate (e.g., they're on the interviewer list)

Each signal is also given an **importance weight** (some clues are more trustworthy than others —
e.g., an email match should count for more than a loose name-spelling match).

For every participant, I calculate:

```
raw_score = (signal1_score × signal1_weight) + (signal2_score × signal2_weight) + ...
confidence = squash(raw_score) → a percentage between 0% and 100%
```

("squash" just means passing the raw number through a sigmoid function so it always lands
between 0–100%, no matter how many signals are added up.)

The participant with the highest confidence score is flagged as "the candidate," and I will
always show the individual signal scores next to the final number — this is what makes the
system **explainable**: instead of just saying "80% confident," it can say *"80% confident
because: name closely matches invite (+0.4), email matches (+0.5), speaking pattern matches a
typical interviewee (+0.2), not on interviewer list (+0.1)."*

## 3. How does the confidence update in real time?

The system re-checks its guess every time something new happens in the meeting — this is what
makes it "live" rather than a one-time guess at the start.

```
New event happens (participant joins, someone speaks, new transcript line appears)
        ↓
Recalculate the relevant signal(s) for the affected participant(s)
        ↓
Recompute that participant's overall confidence score
        ↓
Update the ranked list of participants + confidence + explanation shown on screen
```

Early in the meeting, confidence will be low/uncertain for everyone (few clues have appeared
yet). As more people speak, transcript builds up, and screen shares happen, confidence should
sharpen toward one clear top participant.

## 4. Assumptions

- I do not have live access to real Zoom/Google Meet/Microsoft Teams accounts or their real-time
  APIs, so this prototype **simulates a meeting** using fake/synthetic data shaped the same way
  real platform data would look (participant list, join/leave events, speaking activity,
  speaker-attributed transcript lines, calendar invite details).
- In a real production version, this simulated event feed would be replaced by each platform's
  real-time webhook/API (e.g., Zoom's real-time media and webhook APIs) without changing the
  core signal-scoring logic.
- Webcam-based face matching is treated as an optional/stretch signal, since a reference photo of
  the candidate may not always be available.
- All weights assigned to each signal are a reasonable starting point based on judgment, not
  learned from real historical data — with more real interview data, these weights could be
  tuned or learned automatically (this is one of the "bonus points" the challenge mentions:
  continuing to learn as more data becomes available).

## 5. Tech stack

- **Backend / logic**: Python + FastAPI — handles the simulated event stream, runs each signal
  calculation, and computes the live confidence score.
- **LLM calls**: used for the transcript-content signal (judging whether dialogue sounds like an
  interview answer) and for generating a plain-English explanation of the final confidence score.
- **Frontend**: a simple web page (or Streamlit app) showing each participant with a live-updating
  confidence bar and the list of reasons behind their score.
- **Communication between backend and frontend**: WebSocket, so confidence updates push to the
  screen instantly as new events come in, rather than needing a page refresh.
