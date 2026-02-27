import subprocess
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
            capture_output=True,
            text=True,
            cwd=os.getcwd(),
        )
        url = result.stdout.strip()

        if not url:
            return {"error": "No git remote named 'origin' found"}

        https_match = re.search(
            r"dev\.azure\.com/([^/]+)/([^/]+)/_git/([^/]+)", url
        )
        if https_match:
            return {
                "org_url": f"https://dev.azure.com/{https_match.group(1)}",
                "project": https_match.group(2),
                "repo": https_match.group(3),
            }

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
