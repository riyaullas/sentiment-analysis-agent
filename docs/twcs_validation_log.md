# TWCS Validation Log

> **Status note (2026-12-05):** this log records the acquisition checks of 2026-11-30 and stops there. The later processing ran successfully: `prepare-twcs` read 2,811,774 tweets, giving 1,537,843 customer messages with the brand resolved for 95.7%, and a 6,000-message random research sample (see `PROGRESS.md`, build phase, and `docs/PROJECT_REPORT.md` §3). The "Next step" and "user actions" below are historical. The mentor's confirmation of non-commercial use is still to be recorded.

## Step 1: Obtain the data and record where it came from (**COMPLETE**, 2026-11-30)

**Completed**
- **Source checked:** the Kaggle page shows Version 10 (516.53 MB) and licence CC BY-NC-SA 4.0. Evidence is in `docs/evidence/`.
- **Download:** the full ZIP, `archive (1).zip`, 176,772,673 bytes, saved on the user's PC at 21:15 IST.
- **Copy and integrity:** the ZIP was copied into `data/raw/twcs/` as `twcs_kaggle_v10_archive.zip` with an identical SHA-256. Every entry passed its CRC check.
- **Extraction:** into `data/raw/twcs/extracted/`, with files set read-only:
  - `twcs/twcs.csv` (516,508,641 bytes)
  - `sample.csv` (17,357 bytes)
- **Checksums:** SHA-256 recorded for the ZIP and both extracted files (see `twcs_provenance.md`).
- **Git:** `.gitignore` excludes the data.
- **Provenance:** recorded in `docs/twcs_provenance.md`.

**Problems encountered**
1. The Claude browser pane was not signed in to Kaggle. The user signed in.
2. The first save hit an existing, unrelated `archive.zip`. Nothing was overwritten.
3. A download from the browser pane was cut off at 20.6 MB and the ZIP was unreadable. That file was discarded.
4. One stray `sample.csv` was downloaded by an accidental click. It is identical to the copy in the ZIP and is not used.

**Could not be completed**
- **Recreating the folder structure on the user's PC:** only the Downloads folder is connected to this session, and the 516 MB CSV exceeds the 400 MB per-file limit for writing back to the PC.

**User actions still required**
1. Keep `%USERPROFILE%\Downloads\archive (1).zip` as the master copy. Ideally move it into a project folder `sentiment-agent\data\raw\twcs\` on your PC.
2. Get the mentor's confirmation on non-commercial use (CC BY-NC-SA 4.0).

**Next step:** Step 2. Check integrity and licence, at the level of the CSV's encoding and how it parses (whether it can be read cleanly as a CSV). Not started.
