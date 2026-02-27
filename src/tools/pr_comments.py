from azure_client import get_git_client, get_project

VOTE_MAP = {
    10: "Approved",
    5: "Approved with suggestions",
    0: "No vote",
    -5: "Waiting for author",
    -10: "Rejected",
}


def get_pr_comments(repo_name: str, pr_id: int) -> list:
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

        file_path = None
        line = None
        if thread.thread_context:
            ctx = thread.thread_context
            file_path = ctx.file_path
            if ctx.right_file_start:
                line = ctx.right_file_start.line

        for comment in thread.comments:
            if comment.comment_type and str(comment.comment_type) == "CommentType.system":
                continue

            results.append({
                "author": comment.author.display_name if comment.author else None,
                "file": file_path,
                "line": line,
                "body": comment.content,
                "created_at": comment.published_date.isoformat() if comment.published_date else None,
                "thread_status": str(thread.status),
                "is_deleted": comment.is_deleted,
            })

    return results
