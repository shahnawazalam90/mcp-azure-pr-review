# Azure PR Review MCP Server

MCP (Model Context Protocol) server on FastAPI that exposes Azure DevOps PR review tools: PR details, diffs, comments, git context, and saving review reports.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env: set AZURE_DEVOPS_ORG_URL, AZURE_DEVOPS_PAT, AZURE_DEVOPS_PROJECT
```

**PAT:** Azure DevOps → User Settings → Personal Access Tokens → New Token → **Code (Read)** scope.

Optional: `AZURE_DEVOPS_CACHE_DIR` (e.g. `./.azure-devops`) to control the Azure DevOps SDK cache location.

## Run

**SSE (HTTP) – for Cursor/IDE:**

```bash
cd src && python server.py
```

Server: `http://localhost:8000`  
- SSE endpoint: `http://localhost:8000/sse`  
- Health: `http://localhost:8000/health`

**Stdio (CLI):**

```bash
cd src && python server.py --stdio
```

## Docker

```bash
# Build
docker build -t azure-pr-review-mcp .

# Run (pass env from .env file)
docker run -p 8008:8008 --env-file .env azure-pr-review-mcp

# Or pass variables explicitly
docker run -p 8008:8008 \
  -e AZURE_DEVOPS_ORG_URL=https://dev.azure.com/your-org \
  -e AZURE_DEVOPS_PAT=your_pat \
  -e AZURE_DEVOPS_PROJECT=your-project \
  azure-pr-review-mcp
```

Optional: `-e AZURE_DEVOPS_CACHE_DIR=/tmp/ado-cache` to set the SDK cache path inside the container.

**Reload without rebuilding:** Mount your local `src/` so the container uses your code. Then either restart the container to pick up changes, or run with `--reload` so uvicorn restarts on file save:

```bash
# One-time: build the image
docker build -t azure-pr-review-mcp .

# Run with volume (code on host is used inside the container)
docker run -p 8008:8008 --env-file .env \
  -v "$(pwd)/src:/app/src" \
  --name azure-pr-review \
  azure-pr-review-mcp

# After editing code, reload by restarting the container (no rebuild)
docker restart azure-pr-review
```

**Auto-reload on save (dev):** override the command so uvicorn watches for changes; no restart needed:

```bash
docker run -p 8008:8008 --env-file .env \
  -v "$(pwd)/src:/app/src" \
  --name azure-pr-review \
  azure-pr-review-mcp \
  python -m uvicorn server:app --host 0.0.0.0 --port 8008 --reload
```

When using Docker, the server is at `http://localhost:8008` (SSE: `http://localhost:8008/sse`). Point Cursor MCP to that URL if needed.

## Cursor

`.cursor/mcp.json` is set to use `http://localhost:8000/sse`. Start the server above, then use the **azure-pr-review** MCP in Cursor.

**SonarQube quality gates:** Use the SonarQube MCP alongside this server in the same review. In your prompt, call `get_project_quality_gate_status` and `search_sonar_issues_in_projects` (with your Sonar project key and PR id) and add a "SonarQube Quality Gate" section to the report. See **instructions.md § 8** for the full flow and prerequisites (Azure Pipelines + SonarScanner PR decoration, Sonar project key).

## Tools

| Tool | Description |
|------|-------------|
| `get_git_context` | Detect org, project, repo from git remote |
| `get_pr_details` | PR metadata, status, reviewers, changed files |
| `get_pr_diff` | File-level diff between source and target |
| `get_pr_comments` | Review thread and inline comments |
| `save_review_report` | Save review as markdown file |

## Project layout

```
pr-review-mcp/
├── src/
│   ├── server.py        # FastAPI + MCP SSE server
│   ├── azure_client.py   # Azure DevOps client
│   └── tools/
│       ├── pr_details.py
│       ├── pr_diff.py
│       ├── pr_comments.py
│       ├── git_context.py
│       └── save_report.py
├── .env.example
├── .cursor/mcp.json
└── requirements.txt
```
