# TWCS — Provenance Record

**Dataset:** Customer Support on Twitter (TWCS)
**Publisher:** Thought Vector (Stuart Axelbrooke) and 2 collaborators, on Kaggle
**Source URL:** https://www.kaggle.com/datasets/thoughtvector/customer-support-on-twitter
**DOI:** 10.34740/kaggle/dsv/8841 (https://doi.org/10.34740/kaggle/dsv/8841)
**Record created:** 2026-11-30 (UTC 15:46)

Every value below was observed directly unless marked otherwise.

---

## 1. Source page facts

| Item | Value | How verified |
|---|---|---|
| Version shown on Kaggle | **Version 10 (516.53 MB)** | Page text captured 2026-11-27. Screenshot of the Data Explorer panel taken 2026-11-30, 21:06 IST. |
| Licence shown | **CC BY-NC-SA 4.0** | Page text and screenshot captured 2026-11-27 (`docs/evidence/`). On 2026-11-30 the page was reloaded but the licence text was not re-captured. |
| Licensing note on the page | "For commercial applications and use of full dataset, please contact stuart@thoughtvector.io." | Page text, 2026-11-27 |
| Expected update frequency | "Never" | Page text, 2026-11-27 |
| Coverage end date (metadata) | 12/03/2017; no start date given | Metadata panel, 2026-11-27 |
| Collection method (metadata) | "Tweets yielded by periodic searches for mentions of company names." | Metadata panel, 2026-11-27 |
| Download size shown | "Download dataset as zip (177 MB)" | Download menu, 2026-11-30 |
| Download source | A signed Google Cloud Storage URL: `storage.googleapis.com/kaggle-data-sets/4133/8841/bundle/archive.zip?...` (`8841` matches the DOI suffix) | Windows save dialog shown in the user's screenshot (`docs/evidence/save_dialog_kaggle_signed_url_2026-11-30.png`) |

## 2. Download

| Item | Value |
|---|---|
| Method | Kaggle website, "Download dataset as zip", in the user's desktop web browser, signed in to the user's own Kaggle account |
| File name served by Kaggle | `archive.zip` |
| Saved on the user's PC as | `%USERPROFILE%\Downloads\archive (1).zip`. Windows added " (1)" because an unrelated `archive.zip` already existed there. |
| Finished | 2026-11-30 21:15:22 IST (15:45:22 UTC), from the file's modification time on the PC |
| User's machine | Windows (win32, x64) |
| Verification environment | Claude cloud workspace: Linux 6.18 x86_64, Python 3.13.18. The file was copied from the PC through the Claude desktop app's file bridge. |
| Earlier failed attempt | A download from the Claude browser pane stopped at 20,620,513 bytes (`archive1.zip`, SHA-256 f43d7ce7…82fe) and would not open as a ZIP. The user deleted it. It was **not** used. |
| Stray file | `%USERPROFILE%\Downloads\sample.csv` (17,357 bytes) was downloaded separately by an accidental click. Its SHA-256 equals the `sample.csv` inside the ZIP. It is not used. |

## 3. Files and checksums (SHA-256)

**Workspace copy:** `sentiment-agent/data/raw/twcs/`, set read-only.

| File | Size (bytes) | SHA-256 |
|---|---|---|
| `twcs_kaggle_v10_archive.zip` (a renamed copy of `archive (1).zip`; contents identical) | 176,772,673 | `7ffe106c4158c22f79b2a220297e4090dd68fa034c6e58710578ad8cfeea558a` |
| `extracted/twcs/twcs.csv` | 516,508,641 | `cd297fcfa1bf6f99938be242e8e578980bc6d1b96adc8691abec9a39175b03c0` |
| `extracted/sample.csv` | 17,357 | `22a2aba84ef3b19ceb0aa452161474e9db541b9c706f205645412a735e1f7f38` |

- The SHA-256 of the original `archive (1).zip` on the PC equals that of the workspace copy.

**ZIP contents (from the ZIP's own index):**

| Entry | Uncompressed (bytes) | Compressed (bytes) | Timestamp inside the ZIP | CRC-32 |
|---|---|---|---|---|
| `sample.csv` | 17,357 | 6,677 | 2019-09-21 16:27:04 | 0xfd535eca |
| `twcs/twcs.csv` | 516,508,641 | 176,765,696 | 2019-09-21 16:27:10 | 0xc2ae0a69 |

**Integrity checks:**
- Python's `zipfile.testzip()` found no bad entries: every entry's CRC-32 matched.
- Total uncompressed size is 516,525,998 bytes = 516.53 MB (decimal), which matches Kaggle's "Version 10 (516.53 MB)".

## 4. Handling rules
- The files in `data/raw/` are originals and are never edited. All processing happens on copies in `data/interim/`.
- `.gitignore` excludes `data/`, `*.zip` and `*.csv`. The raw data must not be pushed to GitHub or redistributed (CC BY-NC-SA 4.0 and Twitter content).
- Cite as: Thought Vector, *Customer Support on Twitter*, Kaggle, DOI 10.34740/kaggle/dsv/8841, Version 10.

## 5. Not verified
- The original `archive (1).zip` on the user's PC remains the long-term master copy. The workspace copy may not outlast this session.
- No contents of `twcs.csv` (rows, columns, dates, brands) have been inspected yet. That is Step 3.
  - *Update 2026-12-05:* historical. The file has since been processed by `prepare-twcs` (2,811,774 tweets; see `docs/twcs_validation_log.md` and `PROGRESS.md`).
- Whether internship use counts as non-commercial is still to be confirmed by the mentor.
  - *Update 2026-12-16:* the user reported that the mentor approved the request sent that day: (1) loading the full set of customer-opened conversations (786,846 records, frozen evaluation batch excluded) into the user's private ServiceNow developer instance and analysing them in the application, as non-commercial academic use; (2) the question of contacting the publisher about "use of full dataset"; (3) public display of aggregate results only, never tweet text. This record rests on the user's report; the mentor's written reply is kept by the user and is not in this repository.
  - *Update 2026-12-18:* all 786,846 records were imported into the ServiceNow PDI and scored; see `docs/ITSM_PLATFORM.md`. To finish scoring, the masked tweet text (with pseudonymous record keys, no tweet or author IDs) was uploaded to the user's private Google Drive and scored on Google Colab. The user decided this use was theirs to make (2026-12-18); the Drive copy is the user's to delete.
