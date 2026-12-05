"""Command-line entry point: `python -m sentiment_agent <command>`.

Commands
  prepare-twcs        derive customer-message tables + representative sample from raw TWCS
  generate-tickets    create the synthetic ServiceNow-style demo tickets (CSV)
  init-db             create the SQLite schema
  ingest-tickets      load the demo tickets CSV into SQLite
  load-twcs-sample    load the TWCS research sample into SQLite
  score               run the sentiment engine on unscored tickets / TWCS sample rows
  annotation-batch    export a blinded TWCS annotation batch (random + enriched) for humans
  annotation-pack     blind per-annotator labelling sheets + pilot list from the existing batch
  annotation-status   annotation progress and file checks (read-only; no agreement or accuracy)
  evaluate            compare human labels with model predictions (TWCS only)
  export-public       write app_data/ (demo DB + aggregate-only TWCS summary) for the hosted web app
  build-all           prepare-twcs -> generate -> init -> ingest -> load -> score -> annotation-batch -> export
"""
from __future__ import annotations

import argparse
import json
import sys

from .config import load_settings
from .logging_utils import get_logger, setup_logging

log = get_logger("sentiment_agent.cli")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sentiment_agent", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", default=None, help="path to settings.yaml")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ["prepare-twcs", "generate-tickets", "init-db", "ingest-tickets", "load-twcs-sample",
                 "annotation-batch", "export-public", "build-all"]:
        sub.add_parser(name)
    sc = sub.add_parser("score")
    sc.add_argument("--target", choices=["tickets", "twcs", "all"], default="all")
    sc.add_argument("--limit", type=int, default=None)
    pk = sub.add_parser("annotation-pack")
    pk.add_argument("--annotators", nargs="+", default=["A1", "A2"], help="short codes, e.g. A1 A2 (not names)")
    pk.add_argument("--batch", default=None, help="batch name (default: the only batch present)")
    pk.add_argument("--force", action="store_true",
                    help="rebuild blank pack files (refused if any sheet already contains labels)")
    st = sub.add_parser("annotation-status")
    st.add_argument("--batch", default=None, help="batch name (default: the only batch present)")
    st.add_argument("--publish", action="store_true",
                    help="also write the counts-only app_data/annotation_status.json for the public app")
    ev = sub.add_parser("evaluate")
    ev.add_argument("--labels", nargs="*", default=None,
                    help="completed annotation CSVs (default: all *_labels_*.csv in annotations dir)")
    ev.add_argument("--allow-partial", action="store_true",
                    help="compute metrics before every annotator has finished (report is marked partial)")
    args = parser.parse_args(argv)

    settings = load_settings(args.config)
    setup_logging(settings.path("logs_dir"))
    try:
        result = dispatch(args, settings)
    except Exception:  # noqa: BLE001
        log.exception("Command %s failed", args.command)
        return 1
    if result is not None:
        print(json.dumps(result, indent=2, default=str))
    return 0


def dispatch(args, settings):
    cmd = args.command
    if cmd == "prepare-twcs":
        from .twcs.prepare import prepare_twcs
        return prepare_twcs(settings)
    if cmd == "generate-tickets":
        from .tickets.generator import generate_to_csv
        return generate_to_csv(settings)
    if cmd == "init-db":
        from .db.database import Database
        Database(settings.path("database")).init_schema()
        return {"database": str(settings.path("database"))}
    if cmd == "ingest-tickets":
        from .pipeline.ingest import ingest_tickets
        return ingest_tickets(settings)
    if cmd == "load-twcs-sample":
        from .pipeline.ingest import load_twcs_sample
        return load_twcs_sample(settings)
    if cmd == "score":
        from .pipeline.score import score
        return score(settings, target=args.target, limit=args.limit)
    if cmd == "annotation-batch":
        from .evaluation.annotation import build_annotation_batch
        return build_annotation_batch(settings)
    if cmd == "annotation-pack":
        from .evaluation.annotation import build_annotation_pack
        return build_annotation_pack(settings, args.annotators, args.batch, args.force)
    if cmd == "annotation-status":
        from .evaluation.progress import write_status
        return write_status(settings, args.batch, publish=args.publish)
    if cmd == "evaluate":
        from .evaluation.evaluate import run_evaluation
        return run_evaluation(settings, args.labels, allow_partial=args.allow_partial)
    if cmd == "export-public":
        from .pipeline.export_public import export_public
        return export_public(settings)
    if cmd == "build-all":
        from .db.database import Database
        from .evaluation.annotation import build_annotation_batch
        from .pipeline.ingest import ingest_tickets, load_twcs_sample
        from .pipeline.score import score
        from .tickets.generator import generate_to_csv
        from .twcs.prepare import prepare_twcs
        out = {}
        if not settings.path("twcs_research_sample").exists():
            out["prepare_twcs"] = prepare_twcs(settings)
        out["generate_tickets"] = generate_to_csv(settings)
        Database(settings.path("database")).init_schema()
        out["ingest_tickets"] = ingest_tickets(settings)
        out["load_twcs_sample"] = load_twcs_sample(settings)
        out["score"] = score(settings, target="all")
        out["annotation_batch"] = build_annotation_batch(settings)
        from .pipeline.export_public import export_public
        out["export_public"] = export_public(settings)
        return out
    raise ValueError(cmd)


if __name__ == "__main__":
    sys.exit(main())
