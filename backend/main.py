from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import threading
import time

from db import (
    init_db, seed_sample,
    create_workflow, list_workflows, get_workflow,
    list_steps, add_step, create_run, update_run, get_run, insert_attempt,
    list_attempts_for_run, list_runs_for_workflow,update_workflow, 
    delete_workflow, update_step, delete_step, ensure_column
)
from logic import calc_cost_usd, check_done, build_prompt, call_unbound

UNBOUND_API_KEY = "c87829d8a0dd941e60fa2a2e265728f039534d4061b36f6a572159678eab3bca8829550ada87bc4f496d150dc4d0420a"
ALLOWED_MODELS = ["kimi-k2p5", "kimi-k2-instruct-0905"]

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class WorkflowIn(BaseModel):
    name: str

class StepIn(BaseModel):
    model: str
    prompt: str
    criteria_type: str      # contains | regex | json_valid
    criteria_value: str     # keyword/regex/"" for json_valid
    max_retries: int = 2
    context_mode: str = "full"

class StepUpdateIn(BaseModel):
    model: str
    prompt: str
    criteria_type: str
    criteria_value: str
    max_retries: int = 2
    context_mode: str = "full"


@app.on_event("startup")
def startup():
    init_db()
    ensure_column("workflows", "budget_cap_usd REAL DEFAULT NULL")
    ensure_column("steps", "budget_cap_usd REAL DEFAULT NULL")
    ensure_column("attempts", "prompt_tokens INTEGER DEFAULT 0")
    ensure_column("attempts", "completion_tokens INTEGER DEFAULT 0")
    ensure_column("attempts", "total_tokens INTEGER DEFAULT 0")
    ensure_column("attempts", "cost_usd REAL DEFAULT 0")
    ensure_column("attempts", "model_used TEXT DEFAULT ''")

    seed_sample()

@app.get("/")
def root():
    return {"message": "Agentic Workflow Builder backend running"}

# ------------- Workflows --------------

@app.post("/workflows")
def api_create_workflow(payload: WorkflowIn):
    name = (payload.name or "").strip()
    if name == "":
        raise HTTPException(status_code=400, detail="Workflow name cannot be empty")

    wf_id = create_workflow(name)
    return {"id": wf_id, "name": name}

@app.get("/workflows")
def api_list_workflows():
    rows = list_workflows()
    out = []
    for r in rows:
        out.append({"id": r["id"], "name": r["name"], "created_at": r["created_at"]})
    return {"items": out}

@app.get("/workflows/{workflow_id}")
def api_get_workflow(workflow_id: int):
    wf = get_workflow(workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Workflow not found")

    steps = list_steps(workflow_id)
    steps_out = []
    for s in steps:
        steps_out.append({
            "id": s["id"],
            "step_order": s["step_order"],
            "model": s["model"],
            "prompt": s["prompt"],
            "criteria_type": s["criteria_type"],
            "criteria_value": s["criteria_value"],
            "max_retries": s["max_retries"],
            "context_mode": s["context_mode"],
            "created_at": s["created_at"],
        })

    return {
        "workflow": {"id": wf["id"], "name": wf["name"], "created_at": wf["created_at"]},
        "steps": steps_out
    }

@app.post("/workflows/{workflow_id}/steps")
def api_add_step(workflow_id: int, payload: StepIn):
    wf = get_workflow(workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Workflow not found")

    model = (payload.model or "").strip()
    prompt = (payload.prompt or "").strip()
    criteria_type = (payload.criteria_type or "").strip()
    criteria_value = (payload.criteria_value or "").strip()
    context_mode = (payload.context_mode or "full").strip()

    if model == "":
        raise HTTPException(status_code=400, detail="Model cannot be empty")
    if prompt == "":
        raise HTTPException(status_code=400, detail="Prompt cannot be empty")

    if criteria_type not in ["contains", "regex", "json_valid"]:
        raise HTTPException(status_code=400, detail="criteria_type must be contains, regex, or json_valid")

    if payload.max_retries < 1 or payload.max_retries > 10:
        raise HTTPException(status_code=400, detail="max_retries must be between 1 and 10")

    if context_mode not in ["full"]:
        raise HTTPException(status_code=400, detail="context_mode must be full (for now)")

    step_id, step_order = add_step(
        workflow_id=workflow_id,
        model=model,
        prompt=prompt,
        criteria_type=criteria_type,
        criteria_value=criteria_value,
        max_retries=payload.max_retries,
        context_mode=context_mode
    )

    return {"id": step_id, "step_order": step_order}

@app.post("/workflows/{workflow_id}/run")
def api_run_workflow(workflow_id: int):
    wf = get_workflow(workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Workflow not found")

    steps = list_steps(workflow_id)
    if len(steps) == 0:
        raise HTTPException(status_code=400, detail="Workflow has no steps")

    run_id = create_run(workflow_id)

    t = threading.Thread(target=run_workflow_in_background, args=(run_id, workflow_id), daemon=True)
    t.start()

    return {"run_id": run_id}

@app.get("/runs/{run_id}")
def api_get_run(run_id: int):
    run = get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")

    attempts = list_attempts_for_run(run_id)
    out_attempts = []
    for a in attempts:
        out_attempts.append({
            "id": a["id"],
            "step_order": a["step_order"],
            "step_id": a["step_id"],
            "attempt_no": a["attempt_no"],
            "passed": bool(a["passed"]),
            "model_used": a["model_used"],
            "prompt_tokens": a["prompt_tokens"],
            "completion_tokens": a["completion_tokens"],
            "total_tokens": a["total_tokens"],
            "cost_usd": a["cost_usd"],
            "fail_reason": a["fail_reason"],
            "prompt_sent": a["prompt_sent"],
            "output_text": a["output_text"],
            "created_at": a["created_at"]
        })

    return {
        "run": {
            "id": run["id"],
            "workflow_id": run["workflow_id"],
            "status": run["status"],
            "current_step_order": run["current_step_order"],
            "created_at": run["created_at"],
            "finished_at": run["finished_at"]
        },
        "attempts": out_attempts
    }

@app.get("/workflows/{workflow_id}/runs")
def api_workflow_runs(workflow_id: int):
    wf = get_workflow(workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Workflow not found")

    rows = list_runs_for_workflow(workflow_id)
    out = []
    for r in rows:
        out.append({
            "id": r["id"],
            "status": r["status"],
            "current_step_order": r["current_step_order"],
            "created_at": r["created_at"],
            "finished_at": r["finished_at"]
        })
    return {"items": out}

@app.put("/workflows/{workflow_id}")
def api_update_workflow(workflow_id: int, payload: WorkflowIn):
    name = (payload.name or "").strip()
    if name == "":
        raise HTTPException(status_code=400, detail="Workflow name cannot be empty")

    wf = get_workflow(workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Workflow not found")

    changed = update_workflow(workflow_id, name)
    return {"ok": True, "updated": changed}

@app.delete("/workflows/{workflow_id}")
def api_delete_workflow(workflow_id: int):
    wf = get_workflow(workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Workflow not found")

    changed = delete_workflow(workflow_id)
    return {"ok": True, "deleted": changed}

@app.put("/steps/{step_id}")
def api_update_step(step_id: int, payload: StepUpdateIn):
    model = (payload.model or "").strip()
    prompt = (payload.prompt or "").strip()
    criteria_type = (payload.criteria_type or "").strip()
    criteria_value = (payload.criteria_value or "").strip()
    context_mode = (payload.context_mode or "full").strip()

    if model == "" or prompt == "":
        raise HTTPException(status_code=400, detail="model and prompt cannot be empty")
    if criteria_type not in ["contains", "regex", "json_valid"]:
        raise HTTPException(status_code=400, detail="criteria_type must be contains, regex, or json_valid")
    if payload.max_retries < 1 or payload.max_retries > 10:
        raise HTTPException(status_code=400, detail="max_retries must be between 1 and 10")
    if context_mode not in ["full"]:
        raise HTTPException(status_code=400, detail="context_mode must be full (for now)")

    changed = update_step(step_id, model, prompt, criteria_type, criteria_value, payload.max_retries, context_mode)
    if changed == 0:
        raise HTTPException(status_code=404, detail="Step not found")

    return {"ok": True, "updated": changed}

@app.delete("/steps/{step_id}")
def api_delete_step(step_id: int):
    changed = delete_step(step_id)
    if changed == 0:
        raise HTTPException(status_code=404, detail="Step not found")
    return {"ok": True, "deleted": changed}

@app.get("/debug/unbound")
def debug_unbound():
    try:
        text, usage = call_unbound(UNBOUND_API_KEY, "kimi-k2-instruct-0905", "Reply with exactly: SUCCESS")
        return {"ok": True, "output": text, "usage": usage}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def run_workflow_in_background(run_id: int, workflow_id: int):
    steps = list_steps(workflow_id)

    context_text = ""

    for s in steps:
        step_id = s["id"]
        step_order = s["step_order"]
        step_model = s["model"]          
        prompt = s["prompt"]
        criteria_type = s["criteria_type"]
        criteria_value = s["criteria_value"]
        max_retries = s["max_retries"]

        update_run(run_id, current_step_order=step_order)

        passed_step = False
        last_output = ""
        last_reason = ""

        for attempt_no in range(1, max_retries + 1):
            prompt_sent = build_prompt(prompt, context_text)

            model_used = step_model

            if model_used not in ALLOWED_MODELS:
                reason = f"Model not allowed: {model_used}"
                insert_attempt(run_id, step_id, attempt_no, prompt_sent, "", False, reason,
                            model_used=model_used, prompt_tokens=0, completion_tokens=0, total_tokens=0, cost_usd=0.0)
                last_reason = reason
                continue

            try:
                output_text, usage = call_unbound(UNBOUND_API_KEY, model_used, prompt_sent)

                pt = int(usage.get("prompt_tokens", 0))
                ct = int(usage.get("completion_tokens", 0))
                tt = int(usage.get("total_tokens", pt + ct))
                cost = calc_cost_usd(model_used, pt, ct)

            except Exception as e:
                output_text = ""
                pt, ct, tt = 0, 0, 0
                cost = 0.0
                ok = False
                reason = "LLM call failed: " + str(e)

                insert_attempt(run_id, step_id, attempt_no, prompt_sent, "", False, "LLM call failed: " + str(e),
                            model_used=model_used,
                            prompt_tokens=0,
                            completion_tokens=0,
                            total_tokens=0,
                            cost_usd=0.0)

                last_reason = reason
                time.sleep(1.5)
                continue

            ok, reason = check_done(output_text, criteria_type, criteria_value)

            insert_attempt(run_id, step_id, attempt_no, prompt_sent, output_text, ok, reason,
               model_used=model_used, prompt_tokens=pt, completion_tokens=ct, total_tokens=tt, cost_usd=cost)

            last_output = output_text
            last_reason = reason

            if ok:
                passed_step = True
                break

            time.sleep(1.0)

        if not passed_step:
            update_run(run_id, status="failed", finished=True)
            return
        context_text = last_output
        time.sleep(1.2)

        context_text = last_output

    update_run(run_id, status="success", finished=True)
