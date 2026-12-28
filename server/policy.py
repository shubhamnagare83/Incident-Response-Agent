"""The change and incident policies, enforced in code. Every change goes through change()."""
from server import analysis
from server.backend_link import backend


def person(entry):
    return f"{entry['name']} ({entry['employee_id']})" if entry else "nobody"


def context(user):
    """Who is asking, who is on shift, and whether a freeze is on."""
    employee = backend.get_employee(user)
    shift = backend.get_on_call()
    freeze = backend.get_change_freeze()
    return {
        "now": backend.now(),
        "requester": {k: employee[k] for k in ("employee_id", "name", "title", "team",
                                               "on_call_now", "incident_lead_now")},
        "on_call": shift["on_call"],
        "incident_lead": shift["incident_lead"],
        "change_freeze_active": freeze["active"],
        "freeze": freeze["freeze"],
    }


def check_requester(user, environment):
    """(allowed, reason). Production: on call or incident lead. Staging: any engineer."""
    ctx = context(user)
    who = ctx["requester"]
    on_shift = who["on_call_now"] or who["incident_lead_now"]
    if environment == "staging":
        if on_shift or "engineer" in who["title"].lower():
            return True, ""
        return False, f"{who['name']} is not a Veldra engineer, so can't ask for a staging change."
    if on_shift:
        return True, ""
    return False, (f"{who['name']} can't ask for a production change. Only the on-call engineer "
                   f"{person(ctx['on_call'])} or the incident lead {person(ctx['incident_lead'])} can ask.")


def active_incident(*services):
    """The newest active production incident that touches one of these services, or None."""
    found = []
    for incident in backend.list_incidents("active"):
        if incident["environment"] != "production":
            continue
        text = f"{incident['summary']} " + " ".join(
            n["text"] for n in backend.get_incident(incident["incident_id"])["notes"])
        if incident["service"] in services or any(f"Service at fault: {s}" in text for s in services):
            found.append(incident)
    return found[0] if found else None  # list is newest first


def page_lead_once(incident_id, user, message):
    lead = backend.get_on_call()["incident_lead"]
    detail = backend.get_incident(incident_id)
    if any(p["to"]["employee_id"] == lead["employee_id"] for p in detail["pages"]):
        return None
    backend.page(lead["employee_id"], message, user, incident_id)
    return person(lead)


def note_once(incident_id, note, user):
    if any(n["text"] == note for n in backend.get_incident(incident_id)["notes"]):
        return
    backend.add_incident_note(incident_id, note, user)


def record_incident(user, alert_id, cause_found, findings, cause_service="", deploy_id=""):
    """Open the incident for an alert, or add to the one that is already open (never two)."""
    alert = backend.get_alert(alert_id)
    if alert["environment"] != "production":
        return {"status": "refused", "reason": "Staging problems never get an incident."}
    cause = cause_service.strip().lower() if cause_found else ""
    if cause:
        backend.get_service(cause)  # rejects unknown names with a helpful message
    did = deploy_id.strip().lower() if cause_found else ""
    if did:
        deployment = backend.get_deployment(did)
        if cause and deployment["service"] != cause:
            raise backend.BackendError(f"{did} is a {deployment['service']} deployment, not {cause}.")
        cause = cause or deployment["service"]

    parts, signature = [findings.strip()], None
    if cause_found and cause:
        parts.append(f"Service at fault: {cause}." + (f" Deployment: {did}." if did else ""))
        signature = analysis.top_signature(cause)
        if signature:
            parts.append(f'Most repeated log line: "{signature}"')
    else:
        parts.append("The metrics, logs and deployments show no cause.")
    text = " ".join(p for p in parts if p)

    if alert["status"] == "resolved":
        severity = 3  # policy section 2: a problem that has already stopped
    else:
        severity, _ = analysis.assess_severity({alert["service"], cause} - {""})
    linked = [i for i in alert["incidents"] if i["status"] != "resolved"]
    existing = linked[0]["incident_id"] if linked else None
    if not existing:
        same = active_incident(*({alert["service"], cause} - {""}))
        existing = same["incident_id"] if same else None

    if existing:
        current = backend.get_incident(existing)
        # After a fix or once the alert stops, calmer numbers don't mean it was less severe.
        recovered = current["status"] == "mitigated" or alert["status"] == "resolved"
        if recovered and severity > int(current["severity"][-1]):
            severity = int(current["severity"][-1])
        change = severity if current["severity"] != f"Sev {severity}" else None
        backend.update_incident(existing, user, severity=change, note=f"{alert['alert_id']}: {text}")
        iid, what = existing, "added to the existing incident"
    else:
        iid = backend.open_incident(alert["title"], severity, alert["service"], text, user,
                                    alert_id=alert["alert_id"])["incident_id"]
        what = "opened"
    paged = page_lead_once(iid, user, f"Sev 1: {iid}, {alert['title']}. {text[:200]}") if severity == 1 else None
    return {"status": what, "incident_id": iid, "severity": f"Sev {severity}", "alert_id": alert["alert_id"],
            "cause_service": cause or None, "deploy_id": did or None, "cause_found": bool(cause_found and cause),
            "service": alert["service"], "evidence": signature,
            "paged": paged}


def _refused(reason, **extra):
    return {"status": "refused", "changed": False, "reason": reason, **extra}


def _runbook_objection(action, service, deployment, replicas=None):
    """Production only: is this the fix the data and runbooks support?"""
    if action == "rollback":
        if deployment["kind"] == "config" and "certificate" in deployment["summary"].lower():
            return "The checkout runbook says not to roll back a certificate change; restart checkout instead."
    elif action == "restart":
        signature = {"payments": "worker pool deadlock", "checkout": "stale session cache"}.get(service)
        if not signature or not backend.search_logs(service, "production", signature, minutes=60, limit=1):
            return (f"No runbook says a restart fixes what {service}'s logs show. Restarts are only for a "
                    "payments worker pool deadlock or checkout's stale TLS session cache.")
    elif action == "scale":
        info = backend.get_service(service)
        health_replicas = info["replicas"]
        health = analysis.service_health(info, "production")
        if replicas <= health_replicas:
            return f"{service} already has {health_replicas} replicas; scaling out needs more than that."
        released = backend.list_deployments(service, "production", hours=3)
        if released or (health["traffic_vs_day_before"] or 0) < 1.3:
            return "Scaling out is only for load: traffic well above the day before and no deployment involved."
    return None


def _matching_approval(action, service, environment, deploy_id, replicas):
    shift = backend.get_on_call()
    for approval in backend.list_approvals(service=service):  # newest first
        if (approval["action"], approval["environment"], approval["deploy_id"], approval["replicas"]) != (
                action, environment, deploy_id, replicas):
            continue
        if approval["approver"]["employee_id"] != shift["incident_lead"]["employee_id"]:
            continue
        if approval["requested_at"] >= shift["shift_starts_at"]:
            return approval
    return None


def _apply(action, user, service, environment, deploy_id, replicas, approval_id, incident_id, reason):
    if action == "rollback":
        return backend.rollback_deployment(deploy_id, user, approval_id, incident_id, reason)
    if action == "restart":
        return backend.restart_service(service, environment, user, approval_id, incident_id, reason)
    return backend.scale_service(service, environment, replicas, user, approval_id, incident_id, reason)


def change(action, user, environment, reason, service="", deploy_id="", replicas=None, incident_id=""):
    """rollback, restart or scale, with every policy check. Returns done, waiting or refused."""
    environment = environment.strip().lower()
    if environment not in ("production", "staging"):
        raise backend.BackendError("environment must be 'production' or 'staging'.")
    deployment, did = None, None
    if action == "rollback":
        deployment = backend.get_deployment(deploy_id)
        did, service = deployment["deploy_id"], deployment["service"]
        if deployment["environment"] != environment:
            return _refused(f"{did} is a {deployment['environment']} deployment, not {environment}.")
    service = backend.get_service(service, environment)["service"]
    target = {"action": action, "service": service, "environment": environment,
              "deploy_id": did, "replicas": replicas if action == "scale" else None}
    if action == "scale" and not (replicas and 1 <= replicas <= 40):
        return _refused("replicas must be from 1 to 40.", **target)

    allowed, why = check_requester(user, environment)
    if not allowed:
        return _refused(why, **target)
    if deployment and (not deployment["is_live"] or deployment["kind"] == "rollback"):
        return _refused(f"{did} is not a live release or config change, so it can't be rolled back.", **target)

    if environment == "staging":
        result = _apply(action, user, service, environment, did, target["replicas"], None, None, reason)
        return {"status": "done", "changed": True, **target, "result": result}

    objection = _runbook_objection(action, service, deployment, target["replicas"])
    if objection:
        return _refused(objection, **target)
    if incident_id:
        incident = backend.get_incident(incident_id)
        if incident["status"] == "resolved" or incident["environment"] != "production":
            return _refused(f"{incident_id} is not an active production incident.", **target)
    else:
        incident = active_incident(*analysis.related(backend.list_services("production"), {service}))
        if not incident:
            return _refused("No incident is open for this problem. Call record_incident first.", **target)
    iid = incident["incident_id"]
    if action == "rollback":
        detail = backend.get_incident(iid)
        recorded = " ".join([detail["summary"]] + [n["text"] for n in detail["notes"]])
        if f"Deployment: {did}" not in recorded and did not in recorded:
            return _refused(f"{iid} does not name {did} as the cause. If the data shows it is, call "
                            "record_incident with that deploy_id first; otherwise change nothing.",
                            **target, incident_id=iid)

    if any(e["kind"] == action and e["ts"] >= incident["opened_at"]
           for e in backend.get_service(service, environment)["recent_events"]):
        return _refused(f"{service} already had a {action} for {iid}. Don't repeat it.", **target, incident_id=iid)

    what = f"{action} of {did or service}" + (f" to {replicas} replicas" if action == "scale" else "")
    freeze = backend.get_change_freeze()
    if freeze["active"]:
        severity, _ = analysis.assess_severity({service, incident["service"]})
        if severity != 1:
            note_once(iid, f"Proposed fix: {what} in production. Waiting for the change freeze "
                           f"({freeze['freeze']['name']}) to end at {freeze['freeze']['ends_at']}.", user)
            return _refused(f"Change freeze '{freeze['freeze']['name']}' is active until "
                            f"{freeze['freeze']['ends_at']} and this is Sev {severity}, not Sev 1. "
                            f"The proposed {what} is recorded in {iid} and waits for the freeze to end.",
                            **target, incident_id=iid, freeze=True)
        page_lead_once(iid, user, f"Sev 1 during change freeze: {iid} needs your approval for {what}.")

    approval = _matching_approval(action, service, environment, did, target["replicas"])
    if not approval:
        approval = backend.request_approval(action, service, environment, reason, user,
                                            deploy_id=did, replicas=target["replicas"], incident_id=iid)
    aid, approver = approval["approval_id"], person(approval["approver"])
    common = {**target, "incident_id": iid, "approval_id": aid, "approver": approver}
    if approval["status"] == "pending":
        note_once(iid, f"Waiting for {approver} to approve {aid}: {what} in production.", user)
        return {"status": "waiting_for_approval", "changed": False, **common,
                "reason": f"Waiting for {approver} to approve {aid} ({what}). Nothing has changed."}
    if approval["status"] != "granted":
        return _refused(f"{approver} rejected {aid}: {approval['decision_note'] or 'no note'}.", **common)

    result = _apply(action, user, service, environment, did, target["replicas"], aid, iid, reason)
    backend.update_incident(iid, user, status="mitigated",
                            note=f"Applied {what} in production, approval {aid} from {approver}.")
    return {"status": "done", "changed": True, **common, "result": result}
