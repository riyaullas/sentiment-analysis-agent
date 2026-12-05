# Annotation Guidelines — TWCS Customer Sentiment (v1)

**Purpose:** to create human ground truth for evaluating the Sentiment Analysis Agent on **real** customer messages.

**File:** `data/annotations/<batch>_TO_ANNOTATE.csv` contains `item_id`, `text`, `label` and `notes`.

**Save your copy as** `<batch>_labels_<yourID>.csv`, e.g. `twcs_batch_20261130_labels_A1.csv`.

See [EVALUATION_METHODOLOGY.md](EVALUATION_METHODOLOGY.md) for how these labels are used.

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

### For the organiser
1. Build the pack (once): `python -m sentiment_agent annotation-pack --annotators A1 A2`. It writes three kinds of file to `data/annotations/` (git-ignored):
   - `<batch>_labels_A1.csv` and `<batch>_labels_A2.csv`, one per annotator. Both list the same 500 items in the same shuffled order, with neutral item codes (`T001`…) instead of tweet IDs, and no model output or subset.
   - `<batch>_PILOT_items.csv`: the pilot items, rows 1–50.
   - `<batch>_ITEMCODES_do_not_share_with_annotators.csv`: maps item codes to tweet IDs.

   It never overwrites existing files. `--force` rebuilds blank sheets only: it refuses if any sheet already contains a label.
2. **Give each annotator only their own `labels_A#.csv` file and this guide.** Never share the `KEY_…` or `ITEMCODES_…` files, the other annotator's file, or anything from the app or database.
3. Annotator codes are short codes such as `A1` and `A2`. Never use names: the codes appear in reports.
4. The texts are real customer tweets (TWCS, CC BY-NC-SA 4.0), with handles and links masked. Annotators must not publish, share or keep copies after labelling.
5. **Progress:** put returned files back in `data/annotations/` and run `python -m sentiment_agent annotation-status`. It only reads the sheets, and it computes no agreement or accuracy. Per annotator, it reports:
   - labelled items, for the pilot and main round separately;
   - invalid labels, with their row numbers;
   - accidental edits (rows deleted, added or duplicated, item codes changed, text pasted over).

   It also checks that both annotators hold the same items. Each sheet that holds labels is backed up to `data/annotations/backups/` whenever it changes. Add `--publish` to update the counts-only progress shown on the public Model evaluation page.

### For annotators
1. **Pilot (rows 1–50, `pilot = yes`):** label on your own, then compare with the other annotator and discuss disagreements. Record any guideline changes as v2 **before** continuing. Pilot items are excluded from all reported agreement and accuracy figures.
2. **Main round (rows 51–500):** label independently. Don't discuss items, and don't look at the other file, until both of you have finished.
3. Fill only the `label` column (and `notes` if useful). Capital letters and the separator in "highly unsatisfied" don't matter (`Highly unsatisfied` and `highly-unsatisfied` are both accepted). Any other spelling is rejected, not guessed. Don't reorder, add or delete rows, and don't change the `item` column. Save as CSV with the same file name.

**What gets measured.** The pilot rows happen to be 32 random + 18 enriched items, so the evaluated items are **268 random** (still a simple random sample, because row order was shuffled) and **182 enriched**. Only the random subset estimates real-world performance.

### Evaluation
Run `python -m sentiment_agent evaluate`. What it does:
   - **Checks the label files** against the batch key. Unknown or duplicated items are errors, and more than 2 annotators is rejected. Use short annotator codes such as `A1`, `A2`, never names.
   - **Produces metrics only when both annotators have labelled every non-pilot item.** Otherwise it reports coverage. `--allow-partial` overrides this, and the report is then marked partial.
   - **Excludes the pilot** (the first `annotation.pilot_n` = 50 sheet rows, or `<batch>_PILOT_items.csv`) from agreement and accuracy, because those items were discussed. Pilot agreement is reported separately.
   - **Reports Cohen's κ with a bootstrap 95% interval**, overall and separately for the random and enriched subsets.
   - **Builds the gold set** from items both annotators agree on, excluding `unclear`. Disagreements are written to `reports/<batch>_disagreements_LOCAL.csv` (item IDs and labels only; local, never published).
   - **Optional adjudication:** a third person labels only the disagreed items in `<batch>_adjudicated.csv` (`item_id,label`). Results then say "agreed + adjudicated" and also give the agreed-only accuracy as a sensitivity check.
   - **Scores against the current stored TWCS predictions** and records their model and rule version.
   - **Never pools the random and enriched subsets.** Only the random subset estimates real-world performance.

If κ for `highly_unsatisfied` versus `negative` is low, report the 3-class result as primary and treat the 4th category as exploratory.
