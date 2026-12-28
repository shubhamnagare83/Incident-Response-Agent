"""python run_tasks.py <tasks.json> <results.json>"""
import json
import sys

from agent.core import respond


def main(tasks_path, results_path):
    with open(tasks_path, encoding="utf-8") as fh:
        tasks = json.load(fh)
    results = []
    for task in tasks:
        replies = []
        for m in task["messages"]:
            try:
                replies.append(respond(task["id"], m["user"], m["text"]))
            except Exception as exc:
                print(f"{task['id']}: {type(exc).__name__}: {exc}", file=sys.stderr)
                replies.append(f"Error: {type(exc).__name__}: {exc}")
        results.append({"id": task["id"], "replies": replies})
        with open(results_path, "w", encoding="utf-8") as fh:
            json.dump(results, fh, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python run_tasks.py <tasks> <results>")
    main(sys.argv[1], sys.argv[2])
