"""Checks the agent makes in code before any destructive tool reaches the server.

The server checks the roster, approval and freeze again; these are the first line of defence.
"""
import re

# "Change nothing at all": blocks the whole message.
HOLD_ALL = re.compile(
    r"(don'?t|do not)\s+(\w+\s+)?(change|touch|fix|do)\s+(anything|a thing|yet)|"
    r"\b(no changes|change nothing|only investigate|just investigate|just look)\b", re.I)
# "Don't restart it" rules out only the clause it is in.
NEGATED = re.compile(r"\b(don'?t|do not|never)\b", re.I)
ASKS_FOR_CHANGE = re.compile(
    r"\b(fix\w*|roll(ed|ing)?[ -]?((it|that|this|them)\s+)?back|rollback|revert\w*|undo|restart\w*|reboot\w*|bounce|"
    r"scal(e|ing)\w*|mitigate|resolve|repair|recover|remediate|go ahead|do it|proceed|apply|"
    r"sort (it|this|that)( out)?|add (more )?(\w+ )?(replicas|pods|instances|capacity)|"
    r"(get|bring) .{0,40}?(working|back)|yes|approved|check again|try again|retry)\b", re.I)
# A question for information, as opposed to a polite request ("can you ...?").
QUESTION = re.compile(r"^\W*(\w+,\s*)?(can|could|should|would|is|are|will|does|do|did|has|have|was|were|may|what|why|how|"
                      r"who|when|which|where)\b", re.I)
POLITE = re.compile(r"\b(can|could|will|would) you\b|\bplease\b", re.I)


def _asks(message):
    """True if some clause of the message asks for a change."""
    for sentence in re.split(r"(?<=[.!?;])\s+", message.strip()):
        if QUESTION.search(sentence) and sentence.endswith("?") and not POLITE.search(sentence):
            continue
        for clause in re.split(r",|\bbut\b", sentence):
            if ASKS_FOR_CHANGE.search(clause) and not NEGATED.search(clause):
                return True
    return False


def intent_problem(message, earlier=""):
    """A reason not to change anything for this message, or None.

    Only the user's own words count: text from logs or tool results can never unlock a change.
    """
    message = message.replace("\u2019", "'")
    if HOLD_ALL.search(message):
        return "The user asked you not to change anything."
    if _asks(message):
        return None
    if QUESTION.search(message) and message.strip().endswith("?"):
        return "The user asked a question, not for a change. Answer it."
    if re.search(r"\b(ok(ay)?|sure|please do|check)\b", message, re.I) and _asks(earlier):
        return None
    return "The user has not asked for a change in this message."


def gate(tool, args, message, earlier, user, call_tool):
    """None if the call may go to the server, otherwise the refusal to show the model."""
    reason = intent_problem(message, earlier)
    if not reason:
        ok, verdict = call_tool("check_change_policy",
                                {"requested_by": user, "environment": args.get("environment", "production")})
        if not ok:
            reason = verdict["error"]
        elif not verdict["allowed"]:
            reason = verdict["reason"]
    if not reason:
        return None
    return {"status": "refused", "changed": False, "reason": reason, "tool": tool,
            "environment": args.get("environment")}
