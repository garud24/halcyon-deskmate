# halcyon/deskmate/agent.py
MAX_ITERS = 12

def run(email_body: str, broker_id: str) -> dict:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": email_body},
    ]
    for i in range(MAX_ITERS):
        resp = client.chat.completions.create(
            model="gpt-4o", messages=messages, tools=TOOL_SCHEMAS
        )
        msg = resp.choices[0].message
        messages.append(msg)
        if not msg.tool_calls:
            return {"draft": msg.content, "iters": i}
        for call in msg.tool_calls:
            result = TOOLS[call.function.name](**json.loads(call.function.arguments))
            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": json.dumps(result),   # raw, untruncated
            })
    log.warning("deskmate hit iteration cap for %s", broker_id)
    return {"draft": None, "iters": MAX_ITERS}
