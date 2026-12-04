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
3. Run `python -m sentiment_agent evaluate`. What it does:
   - **Checks the label files** against the batch key. Unknown or duplicated items are errors, and more than 2 annotators is rejected. Use short annotator codes such as `A1`, `A2`, never names.
   - **Produces metrics only when both annotators have labelled every non-pilot item.** Otherwise it reports coverage. `--allow-partial` overrides this, and the report is then marked partial.
   - **Excludes the pilot** (the first `annotation.pilot_n` = 50 sheet rows, or `<batch>_PILOT_items.csv`) from agreement and accuracy, because those items were discussed. Pilot agreement is reported separately.
   - **Reports Cohen's κ with a bootstrap 95% interval**, overall and separately for the random and enriched subsets.
   - **Builds the gold set** from items both annotators agree on, excluding `unclear`. Disagreements are written to `reports/<batch>_disagreements_LOCAL.csv` (item IDs and labels only; local, never published).
   - **Optional adjudication:** a third person labels only the disagreed items in `<batch>_adjudicated.csv` (`item_id,label`). Results then say "agreed + adjudicated" and also give the agreed-only accuracy as a sensitivity check.
   - **Scores against the current stored TWCS predictions** and records their model and rule version.
   - **Never pools the random and enriched subsets.** Only the random subset estimates real-world performance.
4. If κ for `highly_unsatisfied` versus `negative` is low, report the 3-class result as primary and treat the 4th category as exploratory.
