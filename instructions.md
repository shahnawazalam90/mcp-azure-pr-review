1. Setup
bashpip install "mcp[cli]" fastapi uvicorn azure-devops msrest python-dotenv
.env:
envAZURE_DEVOPS_ORG_URL=https://dev.azure.com/your-org
AZURE_DEVOPS_PAT=your_personal_access_token_here
AZURE_DEVOPS_PROJECT=your-project-name
```

> To get a PAT: Azure DevOps → User Settings → Personal Access Tokens → New Token → give it **Code (Read)** scope

---

## 2. Project Structure
```
pr-review-mcp/
├── src/
│   ├── server.py
│   ├── azure_client.py
│   └── tools/
│       ├── __init__.py
│       ├── pr_details.py
│       ├── pr_comments.py
│       ├── pr_diff.py
│       ├── git_context.py
│       └── save_report.py
├── .env
└── requirements.txt

3. Azure Client
src/azure_client.py:
pythonimport os
from dotenv import load_dotenv
from azure.devops.connection import Connection
from azure.devops.v7_1.git import GitClient
from msrest.authentication import BasicAuthentication

load_dotenv()

def get_git_client() -> GitClient:
    org_url = os.getenv("AZURE_DEVOPS_ORG_URL")
    pat = os.getenv("AZURE_DEVOPS_PAT")

    if not org_url or not pat:
        raise ValueError("AZURE_DEVOPS_ORG_URL and AZURE_DEVOPS_PAT must be set")

    credentials = BasicAuthentication("", pat)
    connection = Connection(base_url=org_url, creds=credentials)
    return connection.clients.get_git_client()

def get_project() -> str:
    project = os.getenv("AZURE_DEVOPS_PROJECT")
    if not project:
        raise ValueError("AZURE_DEVOPS_PROJECT must be set")
    return project

4. Tools
src/tools/pr_details.py:
pythonfrom azure_client import get_git_client, get_project

def get_pr_details(repo_name: str, pr_id: int) -> dict:
    client = get_git_client()
    project = get_project()

    pr = client.get_pull_request(
        repository_id=repo_name,
        pull_request_id=pr_id,
        project=project,
    )

    # Fetch the list of changed files (iterations contain the commits)
    iterations = client.get_pull_request_iterations(
        repository_id=repo_name,
        pull_request_id=pr_id,
        project=project,
    )

    # Get the changes in the latest iteration
    latest = iterations[-1].id if iterations else 1
    changes = client.get_pull_request_iteration_changes(
        repository_id=repo_name,
        pull_request_id=pr_id,
        iteration_id=latest,
        project=project,
    )

    changed_files = []
    if changes and changes.change_entries:
        for entry in changes.change_entries:
            item = entry.item
            changed_files.append({
                "path": item.path if item else "unknown",
                "change_type": str(entry.change_type),  # add, edit, delete, rename
            })

    return {
        "title": pr.title,
        "description": pr.description,
        "author": pr.created_by.display_name if pr.created_by else None,
        "author_email": pr.created_by.unique_name if pr.created_by else None,
        "status": str(pr.status),
        "source_branch": pr.source_ref_name,  # refs/heads/feature-branch
        "target_branch": pr.target_ref_name,  # refs/heads/main
        "created_at": pr.creation_date.isoformat() if pr.creation_date else None,
        "repository": repo_name,
        "project": project,
        "pr_id": pr_id,
        "merge_status": str(pr.merge_status),
        "is_draft": pr.is_draft,
        "changed_files": changed_files,
        "reviewer_count": len(pr.reviewers) if pr.reviewers else 0,
        "reviewers": [
            {
                "name": r.display_name,
                "vote": r.vote,  # 10=approved, 5=approved with suggestions, -10=rejected
            }
            for r in (pr.reviewers or [])
        ],
    }
src/tools/pr_diff.py:
pythonfrom azure_client import get_git_client, get_project

def get_pr_diff(repo_name: str, pr_id: int) -> list[dict]:
    """
    Fetches the actual file diffs (patches) for each changed file in the PR.
    Uses the PR's merge commit to get the full diff.
    """
    client = get_git_client()
    project = get_project()

    # Get iterations to find base and target commits
    iterations = client.get_pull_request_iterations(
        repository_id=repo_name,
        pull_request_id=pr_id,
        project=project,
    )

    if not iterations:
        return []

    latest = iterations[-1]
    source_commit = latest.source_ref_commit.commit_id if latest.source_ref_commit else None
    target_commit = latest.target_ref_commit.commit_id if latest.target_ref_commit else None

    if not source_commit or not target_commit:
        return []

    # Get the diff between target and source commits
    diff = client.get_commit_diffs(
        repository_id=repo_name,
        project=project,
        diff_common_commit=True,
        base_version_descriptor={"version": target_commit, "versionType": "commit"},
        target_version_descriptor={"version": source_commit, "versionType": "commit"},
    )

    results = []
    if diff and diff.changes:
        for change in diff.changes:
            item = change.get("item", {})
            results.append({
                "path": item.get("path", "unknown"),
                "change_type": change.get("changeType", "unknown"),
                "original_path": change.get("sourceServerItem"),
            })

    return results
src/tools/pr_comments.py:
pythonfrom azure_client import get_git_client, get_project

VOTE_MAP = {
    10: "Approved",
    5: "Approved with suggestions",
    0: "No vote",
    -5: "Waiting for author",
    -10: "Rejected",
}

def get_pr_comments(repo_name: str, pr_id: int) -> list[dict]:
    client = get_git_client()
    project = get_project()

    threads = client.get_threads(
        repository_id=repo_name,
        pull_request_id=pr_id,
        project=project,
    )

    results = []
    for thread in threads:
        if not thread.comments:
            continue

        # Pull thread context (file path + line if it's an inline comment)
        file_path = None
        line = None
        if thread.thread_context:
            ctx = thread.thread_context
            file_path = ctx.file_path
            if ctx.right_file_start:
                line = ctx.right_file_start.line

        for comment in thread.comments:
            if comment.comment_type and str(comment.comment_type) == "CommentType.system":
                continue  # skip system messages like "PR created"

            results.append({
                "author": comment.author.display_name if comment.author else None,
                "file": file_path,
                "line": line,
                "body": comment.content,
                "created_at": comment.published_date.isoformat() if comment.published_date else None,
                "thread_status": str(thread.status),  # active, fixed, wontFix, closed
                "is_deleted": comment.is_deleted,
            })

    return results
src/tools/git_context.py:
pythonimport subprocess
import re
import os

def get_git_context() -> dict:
    """
    Auto-detect Azure DevOps org, project, and repo from the current git remote.
    Handles both HTTPS and SSH Azure remotes.
    
    HTTPS: https://org@dev.azure.com/org/project/_git/repo
    SSH:   git@ssh.dev.azure.com:v3/org/project/repo
    """
    try:
        result = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            capture_output=True, text=True, cwd=os.getcwd()
        )
        url = result.stdout.strip()

        if not url:
            return {"error": "No git remote named 'origin' found"}

        # HTTPS format: https://dev.azure.com/org/project/_git/repo
        https_match = re.search(
            r"dev\.azure\.com/([^/]+)/([^/]+)/_git/([^/]+)", url
        )
        if https_match:
            return {
                "org_url": f"https://dev.azure.com/{https_match.group(1)}",
                "project": https_match.group(2),
                "repo": https_match.group(3),
            }

        # SSH format: git@ssh.dev.azure.com:v3/org/project/repo
        ssh_match = re.search(
            r"ssh\.dev\.azure\.com:v3/([^/]+)/([^/]+)/([^/]+)", url
        )
        if ssh_match:
            return {
                "org_url": f"https://dev.azure.com/{ssh_match.group(1)}",
                "project": ssh_match.group(2),
                "repo": ssh_match.group(3),
            }

        return {"error": f"Could not parse Azure DevOps remote URL: {url}"}

    except Exception as e:
        return {"error": str(e)}
src/tools/save_report.py:
pythonimport os
import time

def save_review_report(pr_id: int, report_markdown: str, output_dir: str = ".") -> str:
    filename = f"pr-review-{pr_id}-{int(time.time())}.md"
    filepath = os.path.join(os.path.abspath(output_dir), filename)

    os.makedirs(output_dir, exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(report_markdown)

    return filepath
src/tools/__init__.py:
pythonfrom .pr_details import get_pr_details
from .pr_diff import get_pr_diff
from .pr_comments import get_pr_comments
from .git_context import get_git_context
from .save_report import save_review_report

5. Main Server
src/server.py:
pythonimport json
import sys
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from mcp.server import Server
from mcp.server.sse import SseServerTransport
from mcp.types import Tool, TextContent
from starlette.routing import Route

from tools import (
    get_pr_details,
    get_pr_diff,
    get_pr_comments,
    get_git_context,
    save_review_report,
)

# ── MCP Server ────────────────────────────────────────────────────────────────

mcp = Server("azure-pr-review")

@mcp.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="get_git_context",
            description="Auto-detect Azure DevOps org URL, project, and repo name from the current git remote",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="get_pr_details",
            description="Fetch PR metadata, status, reviewers, and list of changed files",
            inputSchema={
                "type": "object",
                "properties": {
                    "repo_name": {"type": "string", "description": "Azure DevOps repository name"},
                    "pr_id":     {"type": "integer", "description": "Pull request ID"},
                },
                "required": ["repo_name", "pr_id"],
            },
        ),
        Tool(
            name="get_pr_diff",
            description="Fetch the file-level diff between the PR source and target branches",
            inputSchema={
                "type": "object",
                "properties": {
                    "repo_name": {"type": "string"},
                    "pr_id":     {"type": "integer"},
                },
                "required": ["repo_name", "pr_id"],
            },
        ),
        Tool(
            name="get_pr_comments",
            description="Get all review thread comments on the PR, including inline file comments",
            inputSchema={
                "type": "object",
                "properties": {
                    "repo_name": {"type": "string"},
                    "pr_id":     {"type": "integer"},
                },
                "required": ["repo_name", "pr_id"],
            },
        ),
        Tool(
            name="save_review_report",
            description="Save the completed PR review as a markdown file",
            inputSchema={
                "type": "object",
                "properties": {
                    "pr_id":           {"type": "integer"},
                    "report_markdown": {"type": "string"},
                    "output_dir":      {"type": "string", "default": "./reviews"},
                },
                "required": ["pr_id", "report_markdown"],
            },
        ),
    ]


@mcp.call_tool()
async def call_tool(name: str, arguments: dict):
    try:
        if name == "get_git_context":
            result = get_git_context()
            return [TextContent(type="text", text=json.dumps(result, indent=2))]

        elif name == "get_pr_details":
            result = get_pr_details(
                repo_name=arguments["repo_name"],
                pr_id=arguments["pr_id"],
            )
            return [TextContent(type="text", text=json.dumps(result, indent=2))]

        elif name == "get_pr_diff":
            result = get_pr_diff(
                repo_name=arguments["repo_name"],
                pr_id=arguments["pr_id"],
            )
            return [TextContent(type="text", text=json.dumps(result, indent=2))]

        elif name == "get_pr_comments":
            result = get_pr_comments(
                repo_name=arguments["repo_name"],
                pr_id=arguments["pr_id"],
            )
            return [TextContent(type="text", text=json.dumps(result, indent=2))]

        elif name == "save_review_report":
            filepath = save_review_report(
                pr_id=arguments["pr_id"],
                report_markdown=arguments["report_markdown"],
                output_dir=arguments.get("output_dir", "./reviews"),
            )
            return [TextContent(type="text", text=f"Report saved to: {filepath}")]

        else:
            raise ValueError(f"Unknown tool: {name}")

    except Exception as e:
        return [TextContent(type="text", text=f"Error calling '{name}': {str(e)}")]


# ── FastAPI + SSE ─────────────────────────────────────────────────────────────

sse_transport = SseServerTransport("/messages/")

async def handle_sse(request):
    async with sse_transport.connect_sse(
        request.scope, request.receive, request._send
    ) as streams:
        await mcp.run(streams[0], streams[1], mcp.create_initialization_options())

async def handle_messages(request):
    await sse_transport.handle_post_message(
        request.scope, request.receive, request._send
    )

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Azure PR Review MCP running → http://localhost:8000/sse")
    yield

app = FastAPI(title="Azure PR Review MCP", lifespan=lifespan)
app.router.routes.append(Route("/sse", endpoint=handle_sse))
app.router.routes.append(Route("/messages/", endpoint=handle_messages, methods=["POST"]))

@app.get("/health")
async def health():
    return {"status": "ok", "server": "azure-pr-review-mcp"}


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    if "--stdio" in sys.argv:
        import asyncio
        from mcp.server.stdio import stdio_server

        async def run_stdio():
            async with stdio_server() as (r, w):
                await mcp.run(r, w, mcp.create_initialization_options())

        asyncio.run(run_stdio())
    else:
        uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)

6. Cursor Config
.cursor/mcp.json:
json{
  "mcpServers": {
    "azure-pr-review": {
      "url": "http://localhost:8000/sse"
    }
  }
}
Start it:
bashcd src && python server.py
```

---

## 7. Agent Prompt in Cursor
```
Review Azure DevOps PR #87 using the azure-pr-review MCP tools:

1. Call get_git_context to auto-detect org, project, and repo
2. Call get_pr_details with the repo name and pr_id=87
3. Call get_pr_diff to get the changed files
4. Call get_pr_comments to see existing reviewer feedback
5. Review all changes thoroughly for:
   - Bugs and logic errors
   - Security vulnerabilities
   - Code quality and naming conventions
   - Missing or weak tests
   - Breaking changes or API contract violations
6. Call save_review_report to save the report to ./reviews/

Report format:
## PR Summary
## Changed Files
## Issues Found (🔴 Critical / 🟡 Major / 🟢 Minor)
## Security Concerns
## Test Coverage Assessment
## Existing Reviewer Feedback Summary
## Recommendations
## Overall Verdict (Approve / Approve with suggestions / Request Changes)