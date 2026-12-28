"""Chat with the agent:  python chat.py --user E1071"""
import argparse
import uuid

from agent import core


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--user", required=True, help="your employee ID, for example E1071")
    args = parser.parse_args()
    session = f"chat-{uuid.uuid4().hex[:8]}"
    print("Ask about production. Commands: /new, /summary INC-xxxx, /quit")
    while True:
        try:
            message = input(f"{args.user}> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if message == "/quit":
            break
        if message == "/new":
            session = f"chat-{uuid.uuid4().hex[:8]}"
            continue
        if not message:
            continue
        if message.startswith("/summary "):
            core._setup()
            message = core._client.get_prompt("incident_summary", {"incident_id": message.split()[1]})
        print(core.respond(session, args.user, message), "\n")


if __name__ == "__main__":
    main()
