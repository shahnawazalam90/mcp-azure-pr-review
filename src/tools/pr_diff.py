from azure_client import get_git_client, get_project
from .pr_details import _safe_change_entry


def get_pr_diff(repo_name: str, pr_id: int) -> list[dict]:
    """
    Return per-file change info for the latest PR iteration.

    Note: This currently returns file-level changes (path + change_type),
    not full patch hunks. It uses the same Azure DevOps iteration changes
    API as `get_pr_details`, but exposes just the normalized list.
    """
    client = get_git_client()
    project = get_project()

    iterations = client.get_pull_request_iterations(
        repository_id=repo_name,
        pull_request_id=pr_id,
        project=project,
    )

    if not iterations:
        return []

    latest = iterations[-1]
    changes = client.get_pull_request_iteration_changes(
        repository_id=repo_name,
        pull_request_id=pr_id,
        iteration_id=latest.id,
        project=project,
    )

    results: list[dict] = []
    if changes and getattr(changes, "change_entries", None):
        for entry in changes.change_entries:
            results.append(_safe_change_entry(entry))

    return results
