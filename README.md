# Agentic Workflow Builder

![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-0.95+-green.svg)
![SQLite](https://img.shields.io/badge/Database-SQLite-lightgrey.svg)
![License](https://img.shields.io/badge/License-MIT-orange.svg)

A minimal, robust **agentic workflow runner**. Create workflows composed of ordered steps, execute them in the background, and let the system handle LLM calls, validation, and retries.

This project features built-in **cost tracking**, **token usage monitoring**, and **automated retries** based on specific success criteria.

---

## 📋 Features

### Core Capabilities
- **Workflow Management**: Create, rename, and delete workflows.
- **Step Management**: Add, edit, and reorder execution steps.
- **Background Execution**: Runs occur in background threads to prevent blocking.
- **Validation Criteria**:
  - `contains`: Pass if output contains a specific keyword.
  - `regex`: Pass if output matches a specific pattern.
  - `json_valid`: Pass if output is valid JSON.
- **Context Passing**: Automatically passes the output of the previous step as context to the next.
- **Failure Analysis**: UI displays the specific `fail_reason` and full history of failed attempts.

### Bonus Features (Implemented)
- **Retry Budget**: Configurable `max_retries` per step. If criteria fails, the system auto-retries until the limit is reached.
- **Cost & Token Tracking**: Logs `prompt_tokens`, `completion_tokens`, `total_tokens`, and `cost_usd` for **every single attempt**.

---

## 🛠 Tech Stack

* **Backend**: Python, FastAPI, SQLite (`sqlite3`)
* **Frontend**: Vanilla HTML, TailwindCSS (via CDN), JavaScript
* **LLM Provider**: [Unbound](https://getunbound.ai) (Compatible with OpenAI-format endpoints)

---

## 📂 Project Structure

```text
project-root/
├── backend/
│   ├── main.py          # FastAPI application & endpoints
│   ├── db.py            # Database connection & schema init
│   ├── logic.py         # Core workflow execution logic
│   └── workflow.db      # SQLite database (auto-created)
├── frontend/
│   ├── index.html       # Dashboard (Workflows & Steps)
│   └── run.html         # Live execution view
├── requirements.txt
└── README.md

```

---

## 🚀 Setup & Installation

### 1. Environment Setup

Create and activate a virtual environment:

```bash
python -m venv .venv

# Mac/Linux
source .venv/bin/activate

# Windows
.venv\Scripts\activate

```

### 2. Install Dependencies

```bash
pip install fastapi uvicorn requests

```

### 3. Configure API Key

**Important:** Do not hardcode your API key. Set the `UNBOUND_API_KEY` environment variable.

**Mac/Linux:**

```bash
export UNBOUND_API_KEY="your_unbound_api_key_here"

```

**Windows (PowerShell):**

```powershell
$env:UNBOUND_API_KEY="your_unbound_api_key_here"

```

---

## 🏃‍♂️ Running the Application

### Start the Backend

Navigate to the `backend` folder and run the server:

```bash
cd backend
uvicorn main:app --reload --port 8000

```

*Health Check:* Visit `http://127.0.0.1:8000/` to verify the API is running.

### Start the Frontend

Open a new terminal, navigate to the `frontend` folder, and start a simple HTTP server:

```bash
cd frontend
python -m http.server 5500

```

### Access the App

Open your browser to:
**`http://127.0.0.1:5500/index.html`**

*(Note: The frontend is hardcoded to look for the backend at `http://127.0.0.1:8000`).*

---

## 🧠 How It Works

1. **Initialization**: A user creates a run. The status is set to `running`.
2. **Sequential Execution**: The system iterates through steps based on `step_order`.
3. **Prompt Building**: The system constructs the prompt. Currently uses `context_mode="full"` (previous step's output is injected as context).
4. **LLM Call & Validation**:
* The LLM is called.
* The output is checked against the `criteria_type` (`contains`, `regex`, or `json_valid`).
* **Pass**: Moves to the next step.
* **Fail**: Retries up to `max_retries`.

5. **Completion**:
* If any step exhausts retries, the run is marked `failed`.
* If all steps succeed, the run is marked `success`.

---

## 📖 API Documentation

### Workflows

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/workflows` | List all workflows |
| `POST` | `/workflows` | Create a new workflow |
| `GET` | `/workflows/{id}` | Get workflow details & steps |
| `PUT` | `/workflows/{id}` | Rename a workflow |
| `DELETE` | `/workflows/{id}` | Delete workflow (cascade delete) |

### Steps

| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/workflows/{id}/steps` | Add a step to a workflow |
| `PUT` | `/steps/{id}` | Update step details/criteria |
| `DELETE` | `/steps/{id}` | Delete a step |

**Example Step Payload:**

```json
{
  "model": "kimi-k2-instruct-0905",
  "prompt": "Extract names from this text...",
  "criteria_type": "json_valid",
  "criteria_value": "null",
  "max_retries": 2,
  "context_mode": "full"
}

```

### Runs

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/workflows/{id}/runs` | List history of runs |
| `POST` | `/workflows/{id}/run` | Start a new run |
| `GET` | `/runs/{id}` | Get status and attempts data |

---

## 💾 Database Schema

The system uses a persistent SQLite database (`workflow.db`) with the following relationships:

* **`workflows`**: Metadata (name, budget caps).
* **`steps`**: Definitions, prompts, models, retry logic.
* **`runs`**: Execution instances of a workflow.
* **`attempts`**: Granular log of every LLM call, including:
* Input/Output
* Pass/Fail status
* Token usage & Cost (USD)
* Timestamps



---

## 🗺 Roadmap

* [x] Basic CRUD for Workflows and Steps
* [x] Background execution engine
* [x] Retry logic & Validation criteria
* [x] Token & Cost tracking per attempt
* [ ] Enforce `budget_cap_usd` logic
* [ ] Implement "Pause & Resume" for manual human intervention
* [ ] Add selectable context modes (e.g., `none`, `last_step_only`, `full_history`)
* [ ] User Authentication

```
