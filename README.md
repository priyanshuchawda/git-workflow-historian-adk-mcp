# AI Engineering Memory Layer (MCP-powered)

AI Engineering Memory Layer (MCP-powered) is an ADK-based reasoning system that
explains developer intent from Git history instead of relying only on the
current codebase.

It has three layers:
- `app/`: ADK reasoning layer
- `mcp_server/`: FastMCP Git and code lookup tools
- `service/`: FastAPI `POST /ask` entrypoint
 - `agents/`: ADK Web UI discovery wrappers

## Features
- Recent-history summaries via `get_project_evolution`
- Repo-wide milestone context via `get_repo_story`
- Line-level intent lookup via `deep_blame`
- Commit-message evolution search via `find_related_changes`
- Current symbol discovery via `locate_symbol`
- ADK historian agent with the exact prompt requested
- FastAPI `POST /ask` endpoint for local use and Cloud Run deployment
- Standalone MCP server for any MCP-compatible client

## Project structure
```text
.
├── app/
├── agents/
├── mcp_server/
├── service/
├── tests/
├── DESIGN_SPEC.md
├── Dockerfile
├── pyproject.toml
└── uv.lock
```

## Requirements
- Python 3.11+
- `uv`
- `git`
- One of:
  - `GOOGLE_API_KEY` for Gemini API, or
  - Vertex/Google Cloud credentials plus `GOOGLE_GENAI_USE_VERTEXAI=True`

## Local setup
```bash
uv sync --extra dev
```

Create your local env file:
```bash
cp .env.example .env
```

### Environment
For Gemini API key based usage:
```bash
export GOOGLE_API_KEY="your-api-key"
export GOOGLE_GENAI_USE_VERTEXAI="False"
```

For Vertex AI based usage:
```bash
export GOOGLE_CLOUD_PROJECT="your-gcp-project"
export GOOGLE_CLOUD_LOCATION="us-central1"
export GOOGLE_GENAI_USE_VERTEXAI="True"
```

Optional runtime settings:
```bash
export GIT_WORKFLOW_REPO_PATH="/absolute/path/to/the/repo/you-want-to-analyze"
export GWH_MODEL="gemini-3.1-flash-lite-preview"
export GWH_MCP_SERVER_URL=""  # leave unset to use local stdio MCP
```

You can put the same values in `.env`; the service and MCP server load it automatically.

## Run locally
Start the FastAPI service:
```bash
uv run gwh-api
```

Send a request:
```bash
curl -X POST http://127.0.0.1:8080/ask \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What changed recently?",
    "repo_path": "/absolute/path/to/repo"
  }'
```

Example request for intent lookup:
```bash
curl -X POST http://127.0.0.1:8080/ask \
  -H "Content-Type: application/json" \
  -d '{
    "question": "Why does validate_token exist?",
    "repo_path": "/absolute/path/to/repo"
  }'
```

Example request that forces whole-repo story loading first:
```bash
curl -X POST http://127.0.0.1:8080/ask \
  -H "Content-Type: application/json" \
  -d '{
    "question": "Give me the project story and current direction before I code.",
    "repo_path": "/absolute/path/to/repo",
    "history_mode": "story"
  }'
```

## ADK Web UI (local)
Start the ADK developer UI with only the historian agent visible:
```bash
uv run adk web agents --host 127.0.0.1 --port 8000
```

Open the UI:
```text
http://127.0.0.1:8000/dev-ui/
```

Select `ai_engineering_memory_layer` from the agent list. If port 8000 is busy, pick
another port, for example `--port 8001`.

## Run tests
```bash
uv run ruff check .
uv run pytest
```

## Run ADK eval
Run the full ADK eval workflow:
```bash
uv run python tests/eval/run_adk_eval.py
```

This script prepares the deterministic Git fixture and then runs the three core
eval cases sequentially via `adk eval`, which avoids MCP stdio session
contention during multi-case eval runs.

## MCP server only
Run the MCP server directly over stdio:
```bash
uv run gwh-mcp
```

Standard MCP client config:
```json
{
  "mcpServers": {
    "git-workflow-historian": {
      "command": "uv",
      "args": ["run", "gwh-mcp"],
      "cwd": "/absolute/path/to/git-workflow-historian"
    }
  }
}
```

If your MCP client supports workspace/project roots, this server can infer the
active repository automatically when tool calls omit `repo_path`. This is the
best option for a globally installed MCP server because the current workspace
can determine which repo is in scope.

If you want one fixed target repository by default, add:
```json
{
  "mcpServers": {
    "git-workflow-historian": {
      "command": "uv",
      "args": ["run", "gwh-mcp"],
      "cwd": "/absolute/path/to/git-workflow-historian",
      "env": {
        "GIT_WORKFLOW_REPO_PATH": "/absolute/path/to/repo-to-analyze"
      }
    }
  }
}
```

Repository selection order for MCP tool calls is:
1. Explicit `repo_path` argument
2. Exactly one Git repository found in MCP roots exposed by the client
3. `GIT_WORKFLOW_REPO_PATH`
4. Current working directory

If multiple Git repositories are exposed as MCP roots, the server refuses to
guess and asks the client or agent to pass `repo_path` explicitly.

The MCP layer exposes:
- `get_project_evolution`
- `get_repo_story`
- `locate_symbol`
- `deep_blame`
- `find_related_changes`

Run it as streamable HTTP:
```bash
uv run gwh-mcp --transport streamable-http --host 0.0.0.0 --port 8081
```

The remote MCP endpoint is:
```text
http://127.0.0.1:8081/mcp
```

Use this shape when another MCP client wants to connect over HTTP instead of
stdio.

## Cloud Run deployment
Build locally:
```bash
docker build -t git-workflow-historian .
```

Deploy with `gcloud`:
```bash
gcloud run deploy git-workflow-historian \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars="GOOGLE_GENAI_USE_VERTEXAI=False,GOOGLE_API_KEY=YOUR_API_KEY"
```

If using Vertex AI instead of an API key:
```bash
gcloud run deploy git-workflow-historian \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars="GOOGLE_CLOUD_PROJECT=YOUR_PROJECT,GOOGLE_CLOUD_LOCATION=us-central1,GOOGLE_GENAI_USE_VERTEXAI=True"
```

## Notes
- The agent uses local stdio MCP by default because it is the simplest reliable
  deployment shape for a single-container Cloud Run service.
- If you later deploy the MCP server separately, set `GWH_MCP_SERVER_URL` and
  the agent will switch to streamable HTTP MCP.
