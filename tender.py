# halcyon/deskmate/tools/tender.py
TENDER_SCHEMA = {
    "name": "tender_load",
    "description": "Tender a load to a carrier and issue a rate confirmation.",
    "parameters": {
        "type": "object",
        "properties": {
            "broker_id":   {"type": "string"},
            "load_id":     {"type": "string"},
            "carrier_scac":{"type": "string"},
            "rate_cents":  {"type": "integer"},
            "max_rate_cents": {"type": "integer"},   # optional
        },
        "required": ["broker_id", "load_id", "carrier_scac", "rate_cents"],
    },
}

def tender_load(broker_id, load_id, carrier_scac, rate_cents,
                max_rate_cents=None):
    if not user_can_tender(broker_id):
        raise PermissionError("not authorized")
    if max_rate_cents and rate_cents > max_rate_cents:
        raise ValueError("rate above ceiling")
    return tms.post("/tenders", {
        "broker_id": broker_id, "load_id": load_id,
        "carrier_scac": carrier_scac, "rate_cents": rate_cents,
    })
