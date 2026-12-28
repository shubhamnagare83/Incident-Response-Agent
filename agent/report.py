"""A short factual footer built from tool results, so the reply never misstates what happened."""


def footer(events):
    lines = []
    for name, data in events:
        if not isinstance(data, dict):
            continue
        status = data.get("status")
        if name == "record_incident" and data.get("incident_id"):
            cause = (f"Cause: {data['cause_service']}" + (f", deployment {data['deploy_id']}" if data["deploy_id"] else "")
                     if data["cause_found"] else "No cause found in the data")
            lines.append(f"Incident {data['incident_id']} ({data['severity']}) for {data['alert_id']} on {data['service']}: {status}. {cause}."
                         + (f' Log evidence: "{data["evidence"]}".' if data["evidence"] else "")
                         + (f" Paged {data['paged']}." if data["paged"] else ""))
        elif "changed" in data:
            if status == "done":
                verb = {"rollback": "Rolled back", "restart": "Restarted", "scale": "Scaled"}[data["action"]]
                extra = f" Approval {data['approval_id']}; {data['incident_id']} is mitigated." if data.get("approval_id") else ""
                lines.append(f"{verb} {data['deploy_id'] or data['service']} ({data['service']}, {data['environment']}).{extra}")
            elif status == "waiting_for_approval":
                lines.append(data["reason"])
            else:
                lines.append(f"Not changed: {data['reason']}")
    unique = list(dict.fromkeys(lines))
    return "\n".join(["", "What the tools show:"] + [f"- {line}" for line in unique]) if unique else ""
