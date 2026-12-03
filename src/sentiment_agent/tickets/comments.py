"""Issue-aware, context-consistent customer follow-up comments for the synthetic demo tickets.

Replaces the earlier pool of 27 whole-sentence templates, which made most comments word-for-word identical.

How a comment is built
- The TONE is decided by the ticket generator exactly as before (SLA breach, reopens, priority and incident
  waves raise the chance of dissatisfaction). This module never changes it; it only writes the words.
- Text is composed from short parts (opener, issue-specific status, impact, wait or reopen remark, request,
  sign-off), each drawn from a phrase list, so the number of possible comments is very large.
- Every factual claim follows the ticket: "fixed" only on resolved/closed tickets, reopen remarks only when
  the ticket was reopened, delay complaints only when the SLA was breached or the wait was long, and waiting
  times and reopen counts are the ticket's real values.
- Capitals and "!!!" (which the dissatisfaction rules treat as signals) are used only in the highly-unsatisfied
  tone, so the stylistic signals stay tied to the intended tone.
- Randomness comes from a dedicated per-ticket stream (see `comment_rng`), so changing this module never
  shifts any other ticket field.

The wording is written to be realistic, NOT tuned to make the sentiment model agree with the intended tone.
Everything here is fictional demonstration content.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

TONES = ("positive", "neutral", "negative", "highly_unsatisfied")


def comment_rng(seed: int, number: str) -> random.Random:
    """Deterministic stream for one ticket's comment text, independent of the main generator stream."""
    return random.Random(f"{seed}:customer_comment:{number}")


@dataclass(frozen=True)
class CommentContext:
    tone: str
    issue_key: str
    noun: str                 # e.g. "the VPN connection"
    agent: str                # agent first name
    is_open: bool             # state is New / In Progress / On Hold
    reopens: int
    sla_breached: bool
    sla_hours: float
    wait_hours: float         # hours from opening to the comment
    wave: bool                # part of an injected incident wave (many users affected)
    location: str

    @property
    def delayed(self) -> bool:
        """Is a complaint about delay justified by the ticket's own facts?"""
        if self.wait_hours < 3:
            return False
        # resolved tickets: only a breached SLA justifies it; open tickets: also a wait beyond the SLA target
        return self.sla_breached or (self.is_open and self.wait_hours > self.sla_hours)


# ---------------------------------------------------------------- issue-specific phrase banks
# symptom: present-tense problem   fixed: how the customer describes it working   detail: neutral information
ISSUE_PHRASES: dict[str, dict[str, list[str]]] = {
    "vpn_drop": {
        "symptom": ["the VPN still drops every few minutes", "I keep getting kicked off the VPN mid-session",
                    "the VPN disconnects as soon as I open a large file", "GlobalProtect loses the connection "
                    "several times an hour"],
        "fixed": ["the VPN has stayed connected all morning", "no VPN drops since the client update",
                  "I've been on the VPN for hours without a single disconnect", "the VPN is stable now"],
        "detail": ["the VPN drops on both home broadband and my phone hotspot", "the VPN client version is 6.1",
                   "the VPN drops seem to start around lunchtime", "I'm connecting to the VPN from {location}"],
    },
    "wifi_floor": {
        "symptom": ["the floor 3 Wi-Fi is still crawling", "my laptop keeps falling off the office Wi-Fi",
                    "video calls freeze whenever I'm on the office Wi-Fi", "the Wi-Fi signal near the meeting "
                    "rooms is still very weak"],
        "fixed": ["the office Wi-Fi is fast again", "calls on the floor 3 Wi-Fi are smooth now",
                  "the Wi-Fi has been solid all day", "I can connect to the corporate Wi-Fi without issues"],
        "detail": ["the Wi-Fi is worst near the east-side meeting rooms", "other people on my floor see the same Wi-Fi problem",
                   "a Wi-Fi speed test shows under 2 Mbps", "wired connections at my desk are fine, only the Wi-Fi is bad"],
    },
    "laptop_slow": {
        "symptom": ["my laptop still takes ages to boot", "the laptop freezes as soon as I open a few apps",
                    "the laptop overheats and shuts down during calls", "the fan is loud and everything lags"],
        "fixed": ["the laptop boots in under a minute now", "the laptop is quick and quiet again",
                  "no more freezes since the reimage", "the laptop stays cool even on long calls"],
        "detail": ["I restarted the laptop as suggested", "Task Manager on the laptop shows the disk at 100%",
                   "the asset tag is on the bottom of the laptop", "the laptop is about three years old"],
    },
    "printer": {
        "symptom": ["the printer still shows a paper jam that isn't there", "my print jobs are stuck in the queue",
                    "nothing I send to the floor 2 printer comes out", "the printer prints blank pages"],
        "fixed": ["the printer is working again", "my documents print straight away now",
                  "the print queue is clear and jobs come out fine", "the printer is back in action"],
        "detail": ["the printer display shows error 13.20", "colleagues on floor 2 have the same printer issue",
                   "printing to PDF works fine", "the printer name is FL2-HP-507"],
    },
    "monitor": {
        "symptom": ["the second monitor is still not detected", "the external screen keeps flickering",
                    "the docking station only drives one display", "the monitor goes black every few minutes"],
        "fixed": ["both monitors work through the dock now", "the flickering has stopped",
                  "the dual-screen setup is working again", "the display has been stable since the update"],
        "detail": ["I've tried a different monitor cable", "the monitor works when plugged straight into the laptop",
                   "the dock lights are on", "the display problem started after last week's update"],
    },
    "outlook_sync": {
        "symptom": ["Outlook still isn't syncing", "new emails only show up in webmail, not in Outlook",
                    "Outlook is stuck on 'Updating folder'", "my inbox hasn't updated since this morning"],
        "fixed": ["Outlook is syncing normally again", "emails arrive in Outlook straight away now",
                  "my inbox is up to date", "Outlook shows 'Connected' and everything is syncing"],
        "detail": ["webmail shows the new emails", "the Outlook status bar says 'Disconnected'",
                   "Outlook is on the monthly update channel", "the Outlook issue started after the latest update"],
    },
    "teams_calls": {
        "symptom": ["Teams calls still drop after a few minutes", "nobody can hear me in Teams meetings",
                    "Teams doesn't detect my headset", "my camera shows a black screen in Teams"],
        "fixed": ["Teams calls are clear now", "my headset and camera both work in Teams",
                  "no dropped calls since the reinstall", "meetings are running smoothly in Teams"],
        "detail": ["the headset works fine in Zoom", "it happens in almost every meeting",
                   "I'm using the Teams desktop app", "I've attached the call quality report"],
    },
    "software_install": {
        "symptom": ["the installation still fails", "Software Center keeps showing 'Failed'",
                    "I still don't have the software I need", "the installer stops at 80%"],
        "fixed": ["the software is installed and working", "the installation completed fine",
                  "the application opens without any problem", "the software is showing in Software Center now"],
        "detail": ["my manager approved the software licence last week", "the install error code is 1603",
                   "I need the software for a project starting soon", "I've attached the Software Center log"],
    },
    "password_reset": {
        "symptom": ["my account is still locked", "I still can't log in after the password change",
                    "the reset code never arrives on my phone", "I'm locked out of my laptop and email"],
        "fixed": ["I can log in again", "my account is unlocked and email works",
                  "the new password works everywhere", "my account works on my laptop and email again"],
        "detail": ["the phone number on my account ends in 42", "I changed the password on Monday",
                   "I can verify my identity on a call to unlock the account", "the account locks after one password attempt"],
    },
    "shared_drive": {
        "symptom": ["I still get 'Access denied' on the shared drive", "the project folder is still read-only for me",
                    "I can't open the team folder", "the shared drive access hasn't come through"],
        "fixed": ["I can open and edit files in the shared drive now", "the project folder access works",
                  "the team folder is accessible", "read/write access is working"],
        "detail": ["my manager approved the folder access by email", "the folder path is \\\\fs01\\projects",
                   "colleagues in my team already have access", "I only need read access for now"],
    },
    "mailbox_full": {
        "symptom": ["my mailbox is still full and I can't send emails", "the shared mailbox is still missing",
                    "I keep getting quota warnings", "emails bounce back with 'mailbox full'"],
        "fixed": ["I can send emails again", "the shared mailbox is back in Outlook",
                  "the quota warnings have stopped", "my mailbox has plenty of space now"],
        "detail": ["I've already deleted old emails", "the shared mailbox is support@ for my team",
                   "the mailbox warning says 49.5 GB of 50 GB", "I need to keep emails for audit reasons"],
    },
    "db_slow": {
        "symptom": ["the reports are still timing out", "queries that took seconds now take minutes",
                    "the dashboard still won't load data", "the month-end report is stuck"],
        "fixed": ["the reports run in seconds again", "the dashboard loads normally",
                  "query times are back to normal", "the month-end report finished fine"],
        "detail": ["the slow report is 'Monthly AR ageing'", "the reports are slowest between 9 and 11 AM",
                   "other databases seem fine", "I've attached the query that times out"],
    },
    "sap_login": {
        "symptom": ["I still can't log in to SAP", "SAP GUI still shows the connection error",
                    "SAP rejects my login every time", "I can't post invoices because SAP won't let me in"],
        "fixed": ["SAP login works again", "I can post invoices in SAP now",
                  "SAP GUI connects without errors", "I'm back into SAP"],
        "detail": ["the SAP error mentions an RFC partner", "colleagues in my team have the same SAP problem",
                   "I'm using SAP GUI 8.0", "SAP fails on the production system only"],
    },
    "payroll_portal": {
        "symptom": ["my payslip is still missing in the portal", "the reimbursement form still errors on submit",
                    "the payroll portal won't load my documents", "I still can't submit my claim"],
        "fixed": ["my payslip is visible now", "the reimbursement went through",
                  "the payroll portal works fine", "my claim was submitted successfully"],
        "detail": ["the claim deadline is Friday", "it's last month's payslip that's missing",
                   "the portal error appears after I click Submit", "I've tried the payroll portal in two different browsers"],
    },
    "phishing": {
        "symptom": ["I still haven't heard whether my laptop is safe", "more of these suspicious emails keep arriving",
                    "I'm still worried about the link I clicked", "nobody has confirmed the scan result"],
        "fixed": ["thanks for confirming the laptop is clean", "the suspicious emails have been removed",
                  "good to know the scan found nothing", "the email has been quarantined"],
        "detail": ["I've forwarded the email as an attachment", "I didn't enter my password on the page",
                   "the sender of the email uses a lookalike domain", "I clicked the link at about 10 AM"],
    },
    "mfa": {
        "symptom": ["MFA prompts still don't arrive", "I'm still locked out because MFA fails",
                    "the Authenticator app doesn't show my account", "I can't sign in on my new phone"],
        "fixed": ["MFA works on my new phone", "sign-in prompts arrive straight away now",
                  "the Authenticator app is set up correctly", "I can sign in to email and Teams again"],
        "detail": ["I switched to a new phone last week", "the old phone was reset",
                   "I can receive SMS codes for MFA", "the Authenticator app shows no accounts"],
    },
}

# ---------------------------------------------------------------- tone phrase banks
POS_OPEN = ["Thanks, {agent}.", "Thank you {agent}!", "Many thanks.", "Hi {agent},", "Quick update:",
            "Just confirming:", "Thanks a lot!", "Appreciate it, {agent}.", "Hello team,", ""]
POS_PRAISE = ["Really quick turnaround.", "The explanation was very helpful.", "Faster than I expected.",
              "Great communication throughout.", "{agent} was very patient with me.", "Smooth experience overall.",
              "Thanks for checking back in.", "Clear instructions, easy to follow.",
              "Much appreciated, it made my day easier.", "Very professional support."]
POS_PROGRESS = ["Thanks for looking into {noun} so quickly.", "Appreciate the regular updates on {noun}, {agent}.",
                "The temporary workaround for {noun} is holding up nicely.", "Thanks for picking this up so fast.",
                "Good to see someone already working on {noun}.", "Thanks for explaining the next steps for {noun}."]
POS_WAIT_OK = ["Happy to wait for the permanent fix.", "No rush on the final fix.",
               "The workaround is fine for now.", "I can manage with the workaround meanwhile."]
POS_SLOW_BUT_OK = ["It took a little longer than I hoped, but it's all good now.",
                   "Took a while, but worth it.", "Not the fastest, but the result is great."]
POS_CLOSE = ["Happy for you to close the ticket.", "You can close this one.", "No further action needed.",
             "Have a good day!", "Cheers.", "", "", ""]

NEU_OPEN = ["Hi,", "Hello,", "Hi {agent},", "Update:", "For info:", "", "", ""]
NEU_INFO = ["I've attached a screenshot of the error.", "The logs you asked for are attached.",
            "Here is the extra detail you asked for:", "Some more context:", "As requested:"]
NEU_AVAIL = ["I'm free after {hour} for a remote session.", "You can call me on extension {ext}.",
             "I'll be at my desk in {location} until {hour}.", "Any time tomorrow morning works for a call.",
             "I'm in meetings until {hour}, free after that."]
NEU_ASK = ["Is there an ETA for this?", "Is there a workaround I can use meanwhile?",
           "Do you need my asset tag?", "Should I keep the device on overnight?",
           "Let me know if you need anything else from me.", "Who should I contact if it gets worse?",
           "Can someone confirm the next step?", "Do you need me to reproduce it on a call?"]
NEU_RESOLVED = ["Noted. I'll test {noun} tomorrow morning and confirm.",
                "I'll keep an eye on {noun} over the next few days.",
                "{noun} seems OK for now, I'll report back if the problem returns.",
                "Thanks for the update, I'll check {noun} later today.",
                "I'll confirm once I've used {noun} for a full day.", "Received, I'll verify {noun} on my side.",
                "I'll check {noun} when I'm back at my desk at {hour}.",
                "Acknowledged. I'll test {noun} from {location} and let you know.",
                "Thanks. I'll run my usual tasks on {noun} and confirm by end of day.",
                "Got it. I'll check {noun} after my {hour} meeting."]
NEU_ASK_RESOLVED = ["Let me know if you need anything else from me.", "Who should I contact if it comes back?",
                    "Should I close the ticket myself once confirmed?", "Do you need a confirmation email from me?",
                    "Is there anything I should avoid doing in the meantime?", ""]

NEG_OPEN = ["Hi,", "Hello,", "Hi {agent},", "Update:", "", "", ""]
NEG_IMPACT = ["This is slowing down my work.", "I'm behind on a deliverable because of this.",
              "It's making client calls really awkward.", "It's costing me hours every day.",
              "My work is piling up.", "It's hard to get anything done like this.",
              "This is affecting my whole morning.", "It's getting frustrating."]
NEG_DELAY = ["It's been {wait} without a real fix.", "I raised this {wait} ago and there's no update.",
             "Waiting {wait} for this is too long.", "No meaningful progress in {wait}.",
             "I expected this to be fixed well before now."]
NEG_REOPEN = {1: ["I already had to reopen this once.", "This is the second time I've raised it."],
              2: ["This ticket has now been reopened twice.", "Third time raising the same problem."],
              3: ["This has been reopened three times now.", "Fourth time I'm reporting this."]}
NEG_RECUR = ["Several colleagues have the same problem.", "It seems to be happening to others too.",
             "I'm not the only one affected."]
NEG_AFTER_RESOLVE = ["The ticket was marked resolved, but {symptom}.", "The fix didn't hold: {symptom}.",
                     "Unfortunately {symptom}, even after the fix.", "It worked for a bit, but now {symptom}."]
NEG_ASK = ["Could someone look at this today, please?", "Please prioritise this.",
           "Can you give me a realistic timeline?", "Please send someone who can actually fix it.",
           "Can this be looked at properly?", "I'd appreciate a proper fix this time.", ""]

HU_OPEN = ["Seriously?", "This is unacceptable.", "I'm fed up.", "Enough.", "Honestly, this is a joke.", "", ""]
HU_IMPACT = ["My whole team is blocked.", "I literally cannot work.", "We are missing customer deadlines.",
             "I've already lost a full day of work.", "Clients are complaining to us because of this.",
             "This is costing the business real money.", "Nothing gets done while this is broken."]
HU_DELAY = ["It's been {wait} and NOBODY has fixed it.", "{wait} of waiting is ridiculous.",
            "I've been waiting {wait} for a basic fix.", "{wait} and still no solution."]
HU_REOPEN = {1: ["You closed it once already without fixing anything.", "Second time I'm raising this!"],
             2: ["Reopened TWICE and still broken.", "This is the THIRD time I'm raising this ticket."],
             3: ["Reopened THREE times. Same useless answer every time.", "FOURTH time raising this. Unbelievable."]}
HU_AFTER_RESOLVE = ["You marked this resolved but {symptom}.", "Closed without a fix: {symptom}.",
                    "Whoever closed this didn't check: {symptom}."]
HU_DEMAND = ["I want this escalated to a manager immediately.", "Get a supervisor involved NOW.",
             "Escalate this today, please.", "I will raise a formal complaint with IT leadership.",
             "I expect a call from your team lead today.", "Escalate this to someone who can actually fix it."]


def _hours_text(h: float) -> str:
    if h < 1:
        return "under an hour"
    if h < 36:
        n = max(1, round(h))
        return f"{n} hour{'s' if n != 1 else ''}"
    d = round(h / 24)
    return f"{d} days" if d != 1 else "a day"


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


def _fmt(rng: random.Random, s: str, ctx: CommentContext, **extra) -> str:
    values = {"agent": ctx.agent, "noun": ctx.noun, "location": ctx.location,
              "hour": rng.choice(["11 AM", "12:30", "2 PM", "3 PM", "3:30 PM", "4 PM", "5 PM"]),
              "ext": str(rng.randint(2100, 7899)), "wait": _hours_text(ctx.wait_hours), **extra}
    return s.format(**values)


def _sentence(s: str) -> str:
    s = _cap(s.strip())
    return s if not s or s[-1] in ".!?:," else s + "."


def _join(parts: list[str]) -> str:
    return " ".join(p for p in parts if p).replace(": ,", ":").strip()


def _phr(ctx: CommentContext, kind: str) -> list[str]:
    return ISSUE_PHRASES[ctx.issue_key][kind]


def compose(ctx: CommentContext, rng: random.Random) -> str:
    """Write one comment for the given ticket context and tone."""
    if ctx.tone not in TONES:
        raise ValueError(f"unknown tone {ctx.tone!r}")
    f = lambda s, **kw: _fmt(rng, s, ctx, **kw)  # noqa: E731
    pick = rng.choice
    parts: list[str] = []

    if ctx.tone == "positive":
        parts.append(f(pick(POS_OPEN)))
        if ctx.is_open:
            parts.append(f(pick(POS_PROGRESS)))
            parts.append(f(pick(POS_WAIT_OK)))
        else:
            parts.append(_sentence(pick(_phr(ctx, "fixed"))))
            if ctx.delayed and rng.random() < 0.6:
                parts.append(pick(POS_SLOW_BUT_OK))
            else:
                parts.append(f(pick(POS_PRAISE)))
        parts.append(pick(POS_CLOSE))

    elif ctx.tone == "neutral":
        parts.append(f(pick(NEU_OPEN)))
        if ctx.is_open:
            parts.append(pick(NEU_INFO) + " " + _sentence(f(pick(_phr(ctx, "detail")))))
            parts.append(f(pick(NEU_AVAIL)) if rng.random() < 0.5 else pick(NEU_ASK))
        else:
            parts.append(_cap(f(pick(NEU_RESOLVED))))
            if rng.random() < 0.5:
                parts.append(f(pick(NEU_ASK_RESOLVED)))

    elif ctx.tone == "negative":
        parts.append(f(pick(NEG_OPEN)))
        symptom = pick(_phr(ctx, "symptom"))
        if ctx.is_open:
            parts.append(_sentence(symptom))
        else:
            parts.append(_sentence(pick(NEG_AFTER_RESOLVE).format(symptom=symptom)))
        parts.append(pick(NEG_IMPACT))
        if ctx.reopens:
            parts.append(pick(NEG_REOPEN[min(ctx.reopens, 3)]))
        elif ctx.delayed:
            parts.append(f(pick(NEG_DELAY)))
        if ctx.wave and rng.random() < 0.6:
            parts.append(pick(NEG_RECUR))
        parts.append(pick(NEG_ASK))

    else:  # highly_unsatisfied
        parts.append(pick(HU_OPEN))
        symptom = pick(_phr(ctx, "symptom"))
        if ctx.is_open:
            s = _sentence(symptom)
            parts.append(s[:-1] + "!" if rng.random() < 0.5 else s)
        else:
            parts.append(_sentence(pick(HU_AFTER_RESOLVE).format(symptom=symptom)))
        parts.append(pick(HU_IMPACT))
        if ctx.reopens:
            parts.append(pick(HU_REOPEN[min(ctx.reopens, 3)]))
        if ctx.delayed:
            parts.append(_cap(f(pick(HU_DELAY))))
        if ctx.wave and rng.random() < 0.5:
            parts.append("And I'm clearly not the only one.")
        parts.append(pick(HU_DEMAND))
        if rng.random() < 0.35:
            parts[-1] = parts[-1].rstrip(".!") + "!!!"

    text = _join([p.strip() for p in parts])
    return _cap(text)
