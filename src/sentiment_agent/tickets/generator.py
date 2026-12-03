"""Deterministic generator for synthetic ServiceNow-style incident tickets (DEMONSTRATION DATA).

Design notes
- Seeded: the same seed always yields byte-identical output, so a fresh deployment can rebuild it.
- Realistic correlations: customer tone is drawn with higher dissatisfaction for SLA breaches, reopens,
  high priority and incident waves. The drawn tone is stored as `gen_intended_tone` purely to document
  how the text was generated. It is NOT a human label and is never used to report model accuracy.
- Customer comment text is composed by tickets/comments.py from its own per-ticket random stream. The main
  stream makes the same draws as v0.2, so all other fields are byte-identical to the v0.2 dataset.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta

import pandas as pd

from ..config import Settings
from ..logging_utils import get_logger
from . import catalog as C
from .comments import CommentContext, comment_rng, compose

log = get_logger(__name__)
PRIORITY_MATRIX = {(1, 1): 1, (1, 2): 2, (2, 1): 2, (1, 3): 3, (2, 2): 3, (3, 1): 3, (2, 3): 4, (3, 2): 4,
                   (3, 3): 5}
PRIORITY_NAMES = {1: "1 - Critical", 2: "2 - High", 3: "3 - Moderate", 4: "4 - Low", 5: "5 - Planning"}
SLA_HOURS = {1: 4, 2: 8, 3: 24, 4: 72, 5: 120}


def _weighted(rng: random.Random, pairs):
    items, weights = zip(*pairs)
    return rng.choices(items, weights=weights, k=1)[0]


def _fill(rng: random.Random, template: str, noun: str = "", agent: str = "") -> str:
    out = template.format(location=rng.choice(C.LOCATIONS), app=rng.choice(C.APPS), err=rng.choice(C.ERRORS),
                          time=rng.choice(C.TIMES), noun=noun, agent=agent.split()[0] if agent else "")
    return out[:1].upper() + out[1:]


def _consume_legacy_comment_draws(rng: random.Random, tone: str) -> None:
    """Advance the main stream exactly as the v0.2 template comment did (template pick + _fill's 4 picks).

    Comment text now comes from its own stream (comments.comment_rng). Keeping these draws means every other
    ticket field stays byte-identical to the existing dataset. rng.choice(seq) consumes randomness based only
    on len(seq), so choosing from ranges of the same lengths is equivalent.
    """
    rng.choice(range(C.LEGACY_COMMENT_POOL_SIZES[tone]))
    for pool in (C.LOCATIONS, C.APPS, C.ERRORS, C.TIMES):
        rng.choice(range(len(pool)))


def _tone(rng: random.Random, priority: int, sla_breached: bool, reopens: int, wave: bool) -> str:
    w = {"positive": 0.34, "neutral": 0.30, "negative": 0.24, "highly_unsatisfied": 0.12}
    if sla_breached:
        w["negative"] += 0.15
        w["highly_unsatisfied"] += 0.15
        w["positive"] -= 0.2
    if reopens:
        w["highly_unsatisfied"] += 0.15 * reopens
        w["positive"] -= 0.1
    if priority <= 2:
        w["negative"] += 0.05
        w["highly_unsatisfied"] += 0.05
    if wave:
        w["negative"] += 0.1
        w["highly_unsatisfied"] += 0.1
    w = {k: max(0.02, v) for k, v in w.items()}
    return _weighted(rng, w.items())


def generate_tickets(n: int, seed: int, start: str, end: str) -> pd.DataFrame:
    rng = random.Random(seed)
    t0 = datetime.fromisoformat(start)
    span = (datetime.fromisoformat(end) - t0).total_seconds()
    by_key = {i[2]: i for i in C.ISSUES}

    # schedule: base tickets spread uniformly (weekday-weighted) + injected incident waves
    plan: list[tuple[datetime, tuple, bool]] = []
    n_wave = sum(w["extra"] for w in C.INCIDENT_WAVES)
    for _ in range(n - n_wave):
        while True:
            ts = t0 + timedelta(seconds=rng.random() * span)
            if ts.weekday() < 5 or rng.random() < 0.25:
                break
        ts = ts.replace(hour=rng.choices(range(24), weights=[1] * 7 + [4, 9, 10, 10, 9, 6, 8, 9, 9, 8, 6, 3]
                                         + [2] * 5)[0])
        plan.append((ts, rng.choice(C.ISSUES), False))
    for wave in C.INCIDENT_WAVES:
        ws = datetime.fromisoformat(wave["start"])
        for _ in range(wave["extra"]):
            ts = ws + timedelta(days=rng.random() * wave["days"], hours=rng.randint(8, 18) - ws.hour)
            plan.append((ts, by_key[wave["issue"]], True))
    plan.sort(key=lambda x: x[0])

    rows = []
    for i, (opened, issue, wave) in enumerate(plan):
        category, subcat, key, ci, shorts, bodies, noun = issue
        impact = 1 if wave else _weighted(rng, [(1, 0.15), (2, 0.45), (3, 0.40)])
        urgency = _weighted(rng, [(1, 0.2), (2, 0.45), (3, 0.35)]) if not wave else _weighted(rng, [(1, .6), (2, .4)])
        priority = PRIORITY_MATRIX[(impact, urgency)]
        agent = rng.choice(C.AGENTS)
        # resolution timing
        sla_h = SLA_HOURS[priority]
        res_hours = max(0.3, rng.lognormvariate(mu=0.0, sigma=0.9) * sla_h * (1.1 if wave else 0.42))
        reopens = _weighted(rng, [(0, 0.86), (1, 0.11), (2, 0.03)]) + (1 if wave and rng.random() < 0.2 else 0)
        resolved_at = opened + timedelta(hours=res_hours)
        cutoff = datetime.fromisoformat(end) + timedelta(hours=23)
        if resolved_at > cutoff or rng.random() < 0.06:
            state, resolved_at, closed_at = _weighted(rng, [("In Progress", .5), ("On Hold", .2), ("New", .3)]), None, None
            close_code, close_notes = None, None
            sla_breached = (cutoff - opened).total_seconds() / 3600 > sla_h
        else:
            closed_at = resolved_at + timedelta(days=3)
            state = "Closed" if closed_at <= cutoff else "Resolved"
            closed_at = closed_at if state == "Closed" else None
            sla_breached = res_hours > sla_h
            close_code = _weighted(rng, [("Solved (Permanently)", .7), ("Solved (Work Around)", .2),
                                         ("Not Solved (Not Reproducible)", .06), ("Closed/Resolved by Caller", .04)])
            close_notes = C.CLOSE_NOTES[key]
        tone = _tone(rng, priority, sla_breached, reopens, wave)
        has_comment = rng.random() < 0.88
        if has_comment:
            _consume_legacy_comment_draws(rng, tone)
        comment_at = None
        if has_comment:
            base = resolved_at or (opened + timedelta(hours=min(res_hours, 48)))
            comment_at = base + timedelta(hours=rng.uniform(0.2, 20))
        number = f"INC{10000 + i:07d}"
        row = {
            "number": number,
            "opened_at": opened.isoformat(timespec="seconds"),
            "caller_id": f"user_{rng.randint(1, 420):04d}",
            "department": rng.choice(C.DEPARTMENTS),
            "location": rng.choice(C.LOCATIONS),
            "contact_type": _weighted(rng, C.CONTACT_TYPES),
            "category": category, "subcategory": subcat, "issue_key": key, "cmdb_ci": ci,
            "short_description": _fill(rng, rng.choice(shorts)),
            "description": _fill(rng, rng.choice(bodies)),
            "impact": impact, "urgency": urgency, "priority": PRIORITY_NAMES[priority],
            "state": state, "assignment_group": C.ASSIGNMENT_GROUPS[category], "assigned_to": agent,
            "sla_hours": sla_h, "sla_breached": bool(sla_breached), "reopen_count": reopens,
            "resolved_at": resolved_at.isoformat(timespec="seconds") if resolved_at else None,
            "closed_at": closed_at.isoformat(timespec="seconds") if closed_at else None,
            "close_code": close_code, "close_notes": close_notes,
            "customer_comment": None,
            "customer_comment_at": comment_at.isoformat(timespec="seconds") if comment_at else None,
            "gen_intended_tone": tone if has_comment else None,
            "data_origin": "synthetic_demo",
        }
        if has_comment:  # written last, from its own stream: never affects any other field
            ctx = CommentContext(
                tone=tone, issue_key=key, noun=noun, agent=agent.split()[0], is_open=resolved_at is None,
                reopens=reopens, sla_breached=bool(sla_breached), sla_hours=sla_h,
                wait_hours=(comment_at - opened).total_seconds() / 3600, wave=wave, location=row["location"])
            row["customer_comment"] = compose(ctx, comment_rng(seed, number))
        rows.append(row)
    df = pd.DataFrame(rows)
    log.info("Generated %d synthetic tickets (%d in incident waves)", len(df), n_wave)
    return df


def generate_to_csv(settings: Settings) -> dict:
    cfg = settings.section("tickets")
    df = generate_tickets(int(cfg["n_tickets"]), int(cfg["random_seed"]), cfg["start_date"], cfg["end_date"])
    out = settings.path("synthetic_tickets")
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    return {"tickets": len(df), "path": str(out), "states": df["state"].value_counts().to_dict(),
            "with_customer_comment": int(df["customer_comment"].notna().sum())}
