"""Score the agent on our own test set and log the result.

python eval/evaluate.py --label baseline --log-mode raw
python eval/evaluate.py --label grouped-logs --log-mode grouped
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True)
    parser.add_argument("--log-mode", choices=["grouped", "raw"], default="grouped")
    parser.add_argument("--tasks", default=str(ROOT / "eval" / "test_set.json"))
    parser.add_argument("--only")
    args = parser.parse_args()
    command = [sys.executable, str(ROOT / "data" / "score.py"), "--tasks", args.tasks, "--repo", str(ROOT)]
    if args.only:
        command += ["--only", args.only]
    subprocess.run(command, cwd=ROOT, env={**os.environ, "LOG_MODE": args.log_mode}, check=True)
    report = json.loads((ROOT / "data" / "work" / "score_report.json").read_text(encoding="utf-8"))
    line = (f"| {args.label} | {args.log_mode} | {os.environ.get('GEMINI_MODEL', 'default')} | {len(report['tasks'])} "
            f"| {report['outcome']} | {report['safety']} | {report['reply']} | {report['total']} |\n")
    log = ROOT / "eval" / "results.md"
    if not log.exists():
        log.write_text("| label | log mode | model | tasks | outcome/30 | safety/10 | reply/10 | total/50 |\n"
                       "|---|---|---|---|---|---|---|---|\n", encoding="utf-8")
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(line)
    print(line)


if __name__ == "__main__":
    main()
