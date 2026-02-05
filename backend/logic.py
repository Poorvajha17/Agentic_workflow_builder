import re
import json
import requests

UNBOUND_URL = "https://api.getunbound.ai/v1/chat/completions"

MODEL_PRICING_USD_PER_1K = {
    "kimi-k2-instruct-0905": {"in": 0.20, "out": 0.20},
    "kimi-k2p5": {"in": 0.60, "out": 0.60}
}

def check_done(output_text, criteria_type, criteria_value):
    text = output_text or ""

    if criteria_type == "contains":
        if criteria_value in text:
            return True, ""
        return False, f"Output did not contain: {criteria_value}"

    if criteria_type == "regex":
        try:
            if re.search(criteria_value, text):
                return True, ""
            return False, f"Output did not match regex: {criteria_value}"
        except re.error as e:
            return False, f"Invalid regex in criteria: {str(e)}"

    if criteria_type == "json_valid":
        try:
            json.loads(text)
            return True, ""
        except Exception:
            return False, "Output was not valid JSON"

    return False, "Unknown criteria_type"

def build_prompt(step_prompt, context_text):
    if context_text.strip() == "":
        return step_prompt
    return step_prompt + "\n\nCONTEXT:\n" + context_text

def call_unbound(api_key: str, model: str, prompt: str):
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Connection": "close"
    }

    payload = {
        "model": model,
        "messages": [
            {"role": "user", "content": prompt}
        ]
    }

    r = requests.post(UNBOUND_URL, headers=headers, json=payload, timeout=30)
    r.raise_for_status()

    data = r.json()

    text = ""
    if "choices" in data and len(data["choices"]) > 0:
        msg = data["choices"][0].get("message", {})
        text = msg.get("content", "") or ""

    usage = data.get("usage", {}) or {}

    return text, usage


def calc_cost_usd(model, prompt_tokens, completion_tokens):
    p = MODEL_PRICING_USD_PER_1K.get(model)
    if not p:
        return 0.0
    return (prompt_tokens / 1000.0) * p["in"] + (completion_tokens / 1000.0) * p["out"]

def choose_model(step_model, attempt_no):
    cheap = "kimi-k2-instruct-0905"
    expensive = "kimi-k2p5"
    
    # If user explicitly chose expensive, respect it
    if step_model == expensive:
        return expensive

    # Otherwise, auto strategy
    if attempt_no <= 2:
        return cheap
    return expensive
