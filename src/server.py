import json
import os
import sys
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from mcp.server import Server
from mcp.server.sse import SseServerTransport
from mcp.types import Tool, TextContent
from starlette.routing import Route
from starlette.responses import Response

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
                    "pr_id": {"type": "integer", "description": "Pull request ID"},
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
                    "pr_id": {"type": "integer"},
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
                    "pr_id": {"type": "integer"},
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
                    "pr_id": {"type": "integer"},
                    "report_markdown": {"type": "string"},
                    "output_dir": {"type": "string", "default": "./reviews"},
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
    return Response()


async def handle_messages(request):
    await sse_transport.handle_post_message(
        request.scope, request.receive, request._send
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Azure PR Review MCP running → http://localhost:8000/sse")
    yield


app = FastAPI(title="Azure PR Review MCP", lifespan=lifespan)


@app.get("/")
async def root():
    return {
        "server": "azure-pr-review-mcp",
        "endpoints": ["/health", "/test-connection", "/sse"],
    }


@app.get("/health")
async def health():
    return {"status": "ok", "server": "azure-pr-review-mcp"}


@app.get("/test-connection")
async def test_connection():
    """Test Azure DevOps connection and env config. Returns the actual error on failure."""
    try:
        from azure_client import get_git_client, get_project

        client = get_git_client()
        project = get_project()
        repos = client.get_repositories(project=project)
        repo_names = [r.name for r in (repos or [])]
        return {
            "status": "ok",
            "project": project,
            "repo_count": len(repo_names),
            "repos": repo_names[:20],
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "error_type": type(e).__name__,
        }


# SSE routes (append after GET routes so /health and /test-connection match first)
app.router.routes.append(Route("/sse", endpoint=handle_sse))
app.router.routes.append(Route("/messages/", endpoint=handle_messages, methods=["POST"]))


# ── Entry point ─────────────────────────────────────────────────────────────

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
