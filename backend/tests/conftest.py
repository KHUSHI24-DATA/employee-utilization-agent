import pytest

from app.config import Settings
from app.container import build_container


@pytest.fixture
def settings(tmp_path) -> Settings:
    """Settings that never read the real .env file or reach a real system."""
    return Settings(_env_file=None, data_dir=tmp_path / "data", static_dir=tmp_path / "no-ui", allowed_hosts="testserver",
                    gcp_project="example-project", gcp_allowed_projects="example-project")  # fmt: skip


@pytest.fixture
async def container(settings):
    built = build_container(settings)
    yield built
    await built.close()
