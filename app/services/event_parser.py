from typing import Any, Dict, List, Tuple


def extract_ticket_identifiers(
    payload: Dict[str, Any],
) -> Tuple[List[str], List[str]]:
    """Extracts deduplicated lists of ticket_ids and ticket_keys
    from arbitrary event payloads."""
    if not isinstance(payload, dict):
        return [], []

    ticket_ids = set()
    ticket_keys = set()

    # Standard single ticket events (ticket created/updated, comment created, etc.)
    if payload.get("ticket_id"):
        ticket_ids.add(str(payload["ticket_id"]))
    if payload.get("ticket_key"):
        ticket_keys.add(str(payload["ticket_key"]))

    # Bulk events (ticket assigned / bulk updated)
    for list_key in ("tickets", "items"):
        items = payload.get(list_key)
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict):
                    if item.get("ticket_id"):
                        ticket_ids.add(str(item["ticket_id"]))
                    if item.get("ticket_key"):
                        ticket_keys.add(str(item["ticket_key"]))

    # Webhook push events (github push, gitlab push)
    if isinstance(payload.get("ticket_keys"), list):
        ticket_keys.update(str(key) for key in payload["ticket_keys"] if key)

    if isinstance(payload.get("ticket_contexts"), list):
        for ctx in payload["ticket_contexts"]:
            if isinstance(ctx, dict) and ctx.get("ticket_key"):
                ticket_keys.add(str(ctx["ticket_key"]))

    return list(ticket_ids), list(ticket_keys)
