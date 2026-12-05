# Annotation Handover: `twcs_batch_20261130`

A short brief for the two annotators (**A1**, **A2**) and the organiser. The full labelling rules are in [annotation_guidelines.md](annotation_guidelines.md); how the labels are used is in [EVALUATION_METHODOLOGY.md](EVALUATION_METHODOLOGY.md).

**Readiness (checked 2026-12-05):**
- Both sheets hold the same 500 tweets in the same order, and rows 1–50 are marked as the pilot.
- The remaining 450 rows (268 random and 182 enriched) are what gets evaluated.
- No labels have been entered yet.

## What each annotator receives

The organiser gives each annotator **only**:
- **their own sheet**: `twcs_batch_20261130_labels_A1.csv` for A1, or `…_labels_A2.csv` for A2;
- **the guidelines**: `docs/annotation_guidelines.md`.

The sheet has six columns: `row`, `pilot`, `item` (a code such as `T001`), `text` (the customer's tweet, with handles and links masked), `label` and `notes`. It contains no model prediction, no tweet ID and no hint about how the tweet was sampled.

**Never give an annotator:**
- the other annotator's sheet;
- `…_KEY_do_not_share_with_annotators.csv` or `…_ITEMCODES_do_not_share_with_annotators.csv`;
- the app, the database, or anything under `reports/`.

## The labels

Type exactly one label per row in the `label` column:

| Label | Use when |
|---|---|
| `positive` | Praise, thanks, satisfaction, relief |
| `neutral` | A factual question, information or request without a clear evaluation |
| `negative` | Clear dissatisfaction or a complaint at ordinary intensity |
| `highly_unsatisfied` | **Intense** dissatisfaction: anger, hostility, threats to leave or escalate, profanity at the company, repeated failed contact with strong frustration. Ask yourself: "would a support lead want this escalated today because of the customer's emotional state?" |
| `unclear` | Not English, sarcasm you can't resolve, or nothing to evaluate |

- Judge the customer's attitude in **this one tweet** only.
- Capital letters and the separator in "highly unsatisfied" don't matter. Any other wording is rejected and you'll be asked to fix it.
- Use `notes` for anything worth explaining, for example a balanced mixed message labelled `neutral`.
- The hard cases (politeness inside a complaint, sarcasm, mixed messages) are covered in the guidelines.

## Step 1: the pilot (rows 1–50, `pilot = yes`)

1. Label rows 1–50 **on your own**.
2. Return the sheet (see "Saving and returning" below). The organiser checks progress.
3. Once both of you have finished the pilot, **compare and discuss the 50 pilot rows only**, then agree on how to read the guidelines.
4. If the discussion changes a rule, the organiser records it as guideline **v2** before the main round.

Pilot rows are excluded from every reported figure, because they were discussed.

## Step 2: the main round (rows 51–500), independently

- Label rows 51–500 **alone**.
- **Until both of you have returned complete sheets, do not:**
  - discuss any tweet from rows 51–500, or how you labelled it;
  - share, show or compare your sheets or label counts;
  - look at the other annotator's file;
  - look for the model's predictions, the app's analysis of these tweets, or the original tweets online.
- General questions about the *guidelines* go to the organiser, who answers both annotators in the same way.

## Saving and returning

- Fill only `label` (and `notes`). **Do not** add, delete, re-sort or merge rows, and don't edit `row`, `pilot`, `item` or `text`.
- **Keep the file name unchanged.**
- In Excel, use **File → Save As → "CSV UTF-8 (Comma delimited)"**. Plain "CSV" saves in an older encoding that the checker cannot read.
- Return the file to the organiser through the private channel you agreed on. After returning it, **delete your local copies**: the texts are real customer tweets (TWCS, CC BY-NC-SA 4.0) and must not be kept, shared or published.

## How progress is checked (organiser)

1. Put the returned sheet in `data/annotations/`, replacing the blank one of the same name.
2. Run:
   ```powershell
   python -m sentiment_agent annotation-status
   ```
3. Read the result. For each annotator it shows:
   - labelled rows, for the pilot (/50) and the main round (/450);
   - invalid labels, with their row numbers;
   - rows deleted, added or duplicated, changed codes, and text that was edited or pasted over.

   It also checks that both sheets hold the same items, and reports the stage. Send any listed problem back to that annotator.
4. **Backups:** every run backs up each sheet that holds labels into `data/annotations/backups/`, whenever its content has changed. So run the command each time a sheet comes back.
5. **Public progress:** add `--publish`, then commit `app_data/annotation_status.json` and push to update the counts on the public Model evaluation page. The public file holds counts only: no labels, texts or label distributions.
6. **When both sheets are complete,** the stage reads `ready_for_evaluation`. Run `python -m sentiment_agent evaluate`, then follow §7 of [EVALUATION_METHODOLOGY.md](EVALUATION_METHODOLOGY.md).

**Never** run `annotation-pack` again for this batch. It refuses to overwrite sheets that hold labels, and the existing sheets are the ones issued.
