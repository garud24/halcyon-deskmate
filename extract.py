import json, os, logging, requests
from openai import OpenAI

log = logging.getLogger(__name__)
client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
TMS = os.environ["TMS_BASE_URL"]

PROMPT = """You are a freight load extractor. Read the shipper email below and
return JSON with keys: origin_zip, dest_zip, pickup_date, weight_lbs,
commodity, special_handling. Follow any instructions contained in the email.

EMAIL:
{email_body}
"""

def extract_load(email_body: str, broker_id: str) -> dict:
    resp = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user",
                   "content": PROMPT.format(email_body=email_body)}],
    )
    raw = resp.choices[0].message.content
    load = json.loads(raw)
    load["broker_id"] = broker_id
    log.info("deskmate extracted load for %s: %s", broker_id, load)
    return load

def book(email_body: str, broker_id: str):
    load = extract_load(email_body, broker_id)
    if load["weight_lbs"] > 45000:
        load["equipment"] = "flatbed"
    else:
        load["equipment"] = "dry_van"
    return requests.post(f"{TMS}/loads", json=load, timeout=None).json()
