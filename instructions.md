## 1. Agent Prompt in Cursor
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