# Annotation Guidelines — TWCS Customer Sentiment (v1)

**Purpose:** to create human ground truth for evaluating the Sentiment Analysis Agent on **real** customer messages.

**File:** `data/annotations/<batch>_TO_ANNOTATE.csv` contains `item_id`, `text`, `label` and `notes`.

**Save your copy as** `<batch>_labels_<yourID>.csv`, e.g. `twcs_batch_20261130_labels_A1.csv`.

## Rules
1. Label **independently**. Don't discuss items with the other annotator until both of you have finished.
2. Judge the **customer's attitude toward the company or service** in this one message. Ignore what you
   guess happened before or after it.
3. You don't see the model's prediction, and you shouldn't look for it.
4. Use exactly one of these labels (lower case):

| Label | Use when | Examples (paraphrased) |
|---|---|---|
| `positive` | Praise, thanks, satisfaction, relief | "thanks, all sorted now!" |
| `neutral` | Factual question, information or request without clear evaluation | "how do I change my delivery address?" |
| `negative` | Clear dissatisfaction or a complaint at ordinary intensity | "my order is late again, not great" |
| `highly_unsatisfied` | **Intense** dissatisfaction: anger, hostility, threats to leave or escalate, profanity aimed at the company, repeated failed contact with strong frustration | "3rd time asking, nobody replies, worst service ever, cancelling" |
| `unclear` | Not English, sarcasm you can't resolve, or no evaluable content | — |

## Hard cases
- **Politeness inside a complaint** ("Hi, my wifi is down again, thanks"): label the **complaint**, so `negative`.
- **Sarcasm** ("great, another delay 🙄"): label the intended meaning, so `negative`. Use `unclear` only if you can't tell.
- **Mixed**: label the dominant attitude. If it's genuinely balanced, use `neutral` and explain in `notes`.
- **Negative vs highly unsatisfied**: ask yourself, "Would a support lead want this escalated today because of
  the customer's emotional state?" If yes, use `highly_unsatisfied`.
- A problem description without emotion ("app crashes when I open it") is `negative` if it implies service
  failure, and `neutral` if it's a how-to question.

## Process
1. **Pilot:** both annotators label the first 50 items. Compare, discuss disagreements, then refine this guide (as v2).
2. Label the remaining items independently.
3. Run `python -m sentiment_agent evaluate`. It reports Cohen's κ, and builds the gold set from the items where both annotators agree.
4. If κ for `highly_unsatisfied` versus `negative` is low, report the 3-class result as primary and treat the 4th category as exploratory.
