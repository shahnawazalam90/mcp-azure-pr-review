from azure_client import get_git_client, get_project


def _safe_change_entry(entry) -> dict:
    """
    Normalize a GitPullRequestChange / GitChange entry into a simple dict.
    Handles SDK shape where GitPullRequestChange.change is the actual GitChange,
    plus a few common alternate layouts.
    """
    git_change = getattr(entry, "change", entry)

    # Item can live on either the nested change or the entry itself
    item = getattr(git_change, "item", None) or getattr(entry, "item", None)

    # Try a few likely places for the path
    path = None
    if item is not None:
        path = getattr(item, "path", None)
    if path is None:
        path = (
            getattr(git_change, "new_path", None)
            or getattr(git_change, "original_path", None)
            or getattr(entry, "path", None)
            or getattr(entry, "original_path", None)
        )

    # change_type may exist on either git_change or entry, sometimes camelCased
    change_type = (
        getattr(git_change, "change_type", None)
        or getattr(git_change, "changeType", None)
        or getattr(entry, "change_type", None)
        or getattr(entry, "changeType", None)
    )

    return {
        "path": path or "unknown",
        "change_type": str(change_type) if change_type is not None else "unknown",
    }


def get_pr_details(repo_name: str, pr_id: int) -> dict:
    client = get_git_client()
    project = get_project()

    pr = client.get_pull_request(
        repository_id=repo_name,
        pull_request_id=pr_id,
        project=project,
    )

    iterations = client.get_pull_request_iterations(
        repository_id=repo_name,
        pull_request_id=pr_id,
        project=project,
    )

    latest = iterations[-1].id if iterations else 1
    changes = client.get_pull_request_iteration_changes(
        repository_id=repo_name,
        pull_request_id=pr_id,
        iteration_id=latest,
        project=project,
    )

    changed_files = []
    if changes and getattr(changes, "change_entries", None):
        for entry in changes.change_entries:
            changed_files.append(_safe_change_entry(entry))

    return {
        "title": pr.title,
        "description": pr.description,
        "author": pr.created_by.display_name if pr.created_by else None,
        "author_email": pr.created_by.unique_name if pr.created_by else None,
        "status": str(pr.status),
        "source_branch": pr.source_ref_name,
        "target_branch": pr.target_ref_name,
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
                "vote": r.vote,
            }
            for r in (pr.reviewers or [])
        ],
    }
