import os
from dotenv import load_dotenv
from azure.devops.connection import Connection
from azure.devops.v7_1.git import GitClient
from msrest.authentication import BasicAuthentication

load_dotenv()


def _strip_env(value: str | None) -> str | None:
    """Strip optional surrounding quotes from .env values."""
    if value is None:
        return None
    v = value.strip()
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        return v[1:-1].strip()
    return v


def get_git_client() -> GitClient:
    org_url = _strip_env(os.getenv("AZURE_DEVOPS_ORG_URL"))
    pat = _strip_env(os.getenv("AZURE_DEVOPS_PAT"))

    if not org_url or not pat:
        raise ValueError("AZURE_DEVOPS_ORG_URL and AZURE_DEVOPS_PAT must be set")

    # Normalize: no trailing slash on org URL
    org_url = org_url.rstrip("/")

    credentials = BasicAuthentication("", pat)
    connection = Connection(base_url=org_url, creds=credentials)
    return connection.clients.get_git_client()


def get_project() -> str:
    project = _strip_env(os.getenv("AZURE_DEVOPS_PROJECT"))
    if not project:
        raise ValueError("AZURE_DEVOPS_PROJECT must be set")
    return project
