"""Application settings. Secrets come from the environment or the project .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # The same .env as the onboarding agent works here. Settings this app does not know are ignored.
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    data_dir: Path = PROJECT_ROOT / "data"
    docs_dir: Path = PROJECT_ROOT / "knowledge" / "docs"
    guide_files_dir: Path = PROJECT_ROOT / "knowledge" / "files"
    static_dir: Path = PROJECT_ROOT / "frontend" / "dist"
    allowed_hosts: str = "localhost,127.0.0.1"

    # "mock" keeps the tasks in the practice system. "jira" keeps them as tickets in a Jira test project.
    projects_backend: Literal["mock", "jira"] = "mock"
    jira_base_url: str = ""
    jira_email: str = ""
    jira_api_token: SecretStr = SecretStr("")
    # Not JIRA_PROJECT_KEY: that one belongs to the onboarding agent, and its .env file is shared.
    utilization_jira_project: str = ""
    utilization_jira_issue_type: str = "Task"

    gcp_project: str = ""
    # The app refuses any project not listed here, so a stray GCP_PROJECT in the shell cannot redirect it.
    gcp_allowed_projects: str = ""
    gcp_location: str = "global"
    # "gcloud" uses a named gcloud configuration; "adc" uses the Cloud Run identity.
    gcp_auth: Literal["gcloud", "adc"] = "gcloud"
    gcloud_configuration: str = "onboarding-agent"
    gemini_model: str = "gemini-3.8-flash"
    embedding_model: str = "gemini-embedding-2"
    embedding_dimensions: int = 768

    @model_validator(mode="after")
    def jira_is_complete(self) -> Self:
        details = (self.jira_base_url, self.jira_email, self.jira_api_token.get_secret_value(), self.utilization_jira_project)
        if self.projects_backend == "jira" and not all(details):
            raise ValueError("PROJECTS_BACKEND=jira needs JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN and UTILIZATION_JIRA_PROJECT")
        return self

    @model_validator(mode="after")
    def project_is_allowed(self) -> Self:
        allowed = {name.strip() for name in self.gcp_allowed_projects.split(",")}
        if self.gcp_project and self.gcp_project not in allowed:
            raise ValueError(f"Google Cloud project {self.gcp_project!r} is not in GCP_ALLOWED_PROJECTS")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
