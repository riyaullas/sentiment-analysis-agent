"""Production-readiness check of the REAL sentiment backends (no test doubles).

What this verifies
  1. The pretrained transformer loads from the configured source and produces valid probabilities.
  2. Behavioural canaries: short, author-written, unambiguous sentences with an expected polarity.
     These are smoke tests of wiring (label order, preprocessing, rule layer) - NOT an accuracy
     estimate. Real accuracy comes only from the human-labelled TWCS evaluation.
  3. Edge cases (empty, emoji-only, HTML entities, very long, non-English) do not crash.
  4. Determinism: two passes over the same texts give identical outputs.
  5. Real text: a reproducible random sample of TWCS customer messages scored live by both backends;
     label distributions, inter-backend agreement and throughput. No ground truth -> no accuracy claim.
  6. Synthetic tickets: all 1,000 tickets scored live; cross-tab against the generator's intended tone,
     which only checks that the pipeline is wired sensibly (the generator is not ground truth).
  7. Fallback: SA_BACKEND=vader path and automatic fallback when the transformer cannot load.

Usage:  python scripts/verify_backends.py [--twcs-n 500] [--out reports/verification]
"""
from __future__ import annotations

import argparse
import json
import os
import resource
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from sentiment_agent.config import load_settings  # noqa: E402
from sentiment_agent.evaluation.metrics import cohen_kappa  # noqa: E402
from sentiment_agent.sentiment.backends import TransformerBackend, VaderBackend, load_backend  # noqa: E402
from sentiment_agent.sentiment.engine import SentimentEngine  # noqa: E402

# (text, expected model polarity, expect_highly_unsatisfied)
CANARIES = [
    ("Thank you so much, the engineer fixed my laptop in ten minutes. Brilliant service!", "positive", False),
    ("Great job team, VPN works perfectly now.", "positive", False),
    ("@AmazonHelp thanks, the refund arrived today, really appreciate it", "positive", False),
    ("Really happy with how quickly my password reset was handled.", "positive", False),
    ("Love the new self-service portal, so much easier.", "positive", False),
    ("Please reset my password for the SAP account.", "neutral", False),
    ("Requesting access to the shared finance drive.", "neutral", False),
    ("Printer on floor 3 needs a toner replacement.", "neutral", False),
    ("What time does the service desk open on Saturday?", "neutral", False),
    ("Ticket INC0012345 updated with the log files.", "neutral", False),
    ("Outlook keeps crashing when I open attachments.", "negative", False),
    ("The VPN disconnected again during my client call, very frustrating.", "negative", False),
    ("@VerizonSupport my internet has been down all day", "negative", False),
    ("Still waiting for a reply, this is disappointing.", "negative", False),
    ("This is the THIRD time I have raised this ticket and NOBODY has fixed it. Escalate to your manager now!!!",
     "negative", True),
    ("Absolutely unacceptable. Contacted you 4 times, still broken. I want to speak to a supervisor immediately.",
     "negative", True),
    ("Worst support ever!!! Fix this ASAP, I've been waiting for a week and I'm filing a complaint.",
     "negative", True),
    ("WHY IS THE SYSTEM DOWN AGAIN?? This is ridiculous, escalating to my director.", "negative", True),
]
EDGE_CASES = ["", "   ", "😡😡😡", "&amp; &lt;b&gt;broken&lt;/b&gt;", "http://example.com @user",
              "La aplicación no funciona y nadie responde", "Das System ist wieder ausgefallen",
              ("The application crashes. " * 400).strip(), "!!!!!!!!", "ok"]


def rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def timed(fn, *a):
    t0 = time.perf_counter()
    r = fn(*a)
    return r, time.perf_counter() - t0


def labels_from(probs):
    names = ("negative", "neutral", "positive")
    return [names[max(range(3), key=lambda i: p[i])] for p in probs]


def check_probs(probs) -> bool:
    return all(len(p) == 3 and all(0 <= x <= 1 for x in p) and abs(sum(p) - 1) < 1e-3 for p in probs)


def run(twcs_n: int, out_dir: Path) -> dict:
    s = load_settings()
    report: dict = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "python": sys.version.split()[0]}
    out_dir.mkdir(parents=True, exist_ok=True)

    # ---- 1. load real transformer ----
    mc = s.section("model")
    rss0 = rss_mb()
    tb, load_s = timed(TransformerBackend, mc["name"], s.model_local_path, mc.get("max_length", 256),
                       mc.get("batch_size", 32))
    import torch, transformers  # noqa: E401
    report["transformer"] = {"name": tb.name, "source": str(s.model_local_path or mc["name"]),
                             "load_seconds": round(load_s, 2), "torch": torch.__version__,
                             "transformers": transformers.__version__,
                             "peak_rss_mb_after_load": round(rss_mb(), 1), "rss_mb_before": round(rss0, 1)}
    vb = VaderBackend()
    te, ve = SentimentEngine(s, backend=tb), SentimentEngine(s, backend=vb)

    # ---- 2. canaries ----
    canary_rows = []
    for name, eng in (("transformer", te), ("vader", ve)):
        res = eng.analyze([c[0] for c in CANARIES])
        for (text, exp, exp_hu), r in zip(CANARIES, res):
            canary_rows.append({"backend": name, "text": text, "expected": exp, "got": r.model_label,
                                "expected_highly_unsatisfied": exp_hu,
                                "got_category": r.category, "confidence": round(r.confidence, 3),
                                "reasons": ",".join(r.reasons),
                                "polarity_ok": r.model_label == exp,
                                "hu_ok": (r.category == "highly_unsatisfied") == exp_hu})
    cdf = pd.DataFrame(canary_rows)
    cdf.to_csv(out_dir / "canaries.csv", index=False)
    report["canaries"] = {b: {"n": int(len(g)), "polarity_pass": int(g.polarity_ok.sum()),
                              "highly_unsatisfied_pass": int(g.hu_ok.sum()),
                              "failures": g.loc[~(g.polarity_ok & g.hu_ok),
                                                ["text", "expected", "got", "got_category"]].to_dict("records")}
                          for b, g in cdf.groupby("backend")}

    # ---- 3. edge cases ----
    edge = {}
    for name, eng in (("transformer", te), ("vader", ve)):
        try:
            res = eng.analyze(EDGE_CASES)
            edge[name] = {"ok": check_probs([(r.p_negative, r.p_neutral, r.p_positive) for r in res]),
                          "labels": [r.category for r in res]}
        except Exception as exc:  # noqa: BLE001
            edge[name] = {"ok": False, "error": repr(exc)}
    report["edge_cases"] = edge

    # ---- 5. real text (TWCS) ----
    sample_p = s.path("twcs_research_sample")
    if sample_p.exists():
        tw = pd.read_parquet(sample_p).sample(n=twcs_n, random_state=7)
        texts = tw["text"].astype(str).tolist()
        tp, t_s = timed(tb.predict_proba, texts)
        vp, v_s = timed(vb.predict_proba, texts)
        tp2 = tb.predict_proba(texts[:64])
        tl, vl = labels_from(tp), labels_from(vp)
        agree = sum(a == b for a, b in zip(tl, vl)) / len(tl)
        report["twcs_live"] = {
            "n": len(texts), "sample": "random_state=7 from research_random_v1 sample",
            "valid_probabilities": check_probs(tp) and check_probs(vp),
            "deterministic_transformer": tp[:64] == tp2,
            "transformer_dist": dict(Counter(tl)), "vader_dist": dict(Counter(vl)),
            "backend_agreement": round(agree, 3), "backend_kappa": round(cohen_kappa(tl, vl), 3),
            "transformer_texts_per_sec": round(len(texts) / t_s, 1), "vader_texts_per_sec": round(len(texts) / v_s, 1),
            "peak_rss_mb": round(rss_mb(), 1),
            "note": "No human labels used here; agreement between two models is not accuracy."}
        tw = tw.assign(transformer=tl, vader=vl)
        tw.loc[tw.transformer != tw.vader, ["text", "transformer", "vader"]].head(25).to_csv(
            out_dir / "twcs_disagreements_sample.csv", index=False)
    else:
        report["twcs_live"] = {"skipped": f"{sample_p} not present"}

    # ---- 6. synthetic tickets ----
    tk = pd.read_csv(s.path("synthetic_tickets"))
    desc = (tk["short_description"].fillna("") + ". " + tk["description"].fillna("")).tolist()
    com = tk["customer_comment"].fillna("")
    has_c = com.str.len() > 0
    tres, tk_s = timed(te.analyze, com[has_c].tolist())
    dres = te.analyze(desc)
    ct = pd.crosstab(tk.loc[has_c, "gen_intended_tone"], [r.category for r in tres])
    ct.to_csv(out_dir / "tickets_comment_vs_generator_tone.csv")
    report["tickets_live"] = {
        "n_tickets": int(len(tk)), "n_comments": int(has_c.sum()),
        "comment_categories": dict(Counter(r.category for r in tres)),
        "description_categories": dict(Counter(r.category for r in dres)),
        "comments_per_sec": round(int(has_c.sum()) / tk_s, 1),
        "crosstab_comment_vs_generator_tone": ct.to_dict(),
        "note": "gen_intended_tone is the generator's design intent, not a label; this checks wiring only."}

    # ---- 7. fallback ----
    fb = load_backend({**mc, "name": "this-model/does-not-exist", "allow_fallback": True},
                      Path("/nonexistent/model"))
    try:
        load_backend({**mc, "name": "this-model/does-not-exist", "allow_fallback": False},
                     Path("/nonexistent/model"))
        strict = "did not raise (unexpected)"
    except Exception as exc:  # noqa: BLE001
        strict = f"raised {type(exc).__name__} (expected)"
    report["fallback"] = {"auto_fallback_backend": fb.name, "auto_fallback_is_vader": isinstance(fb, VaderBackend),
                          "allow_fallback_false": strict}
    report["peak_rss_mb_total"] = round(rss_mb(), 1)
    (out_dir / "backend_verification.json").write_text(json.dumps(report, indent=2, default=str))
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--twcs-n", type=int, default=500)
    ap.add_argument("--out", default=str(ROOT / "reports" / "verification"))
    a = ap.parse_args()
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    r = run(a.twcs_n, Path(a.out))
    print(json.dumps({k: v for k, v in r.items() if k != "tickets_live"}, indent=1, default=str)[:6000])
    print(json.dumps(r["tickets_live"], indent=1, default=str)[:3000])
