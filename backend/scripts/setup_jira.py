"""Creates the 21 sample tasks as tickets in your Jira test project. It creates only the missing ones, so it is safe to run again.

uv run python -m scripts.setup_jira
"""

import asyncio

from app.config import get_settings
from app.connectors.base import ConnectorError
from app.container import build_jira
from app.mocks import seed
from app.mocks.api import Outages


async def main() -> None:
    settings = get_settings()
    if settings.projects_backend != "jira":
        print("Jira is off. Set PROJECTS_BACKEND=jira in the .env file first.")
        return
    jira, client = build_jira(settings, Outages())
    project = settings.utilization_jira_project
    try:
        me = await client.get("/rest/api/3/myself")
        found = await client.get(f"/rest/api/3/project/{project}")
        if me.status_code == 401:
            print("Jira did not accept the email and token. Check JIRA_EMAIL and JIRA_API_TOKEN.")
            return
        if found.is_error:
            print(f"The project {project} was not found, or your account cannot open it.")
            return
        types = [t["name"] for t in found.json().get("issueTypes", [])]
        if types and settings.utilization_jira_issue_type not in types:
            print(f"This project has no {settings.utilization_jira_issue_type} tickets. Set UTILIZATION_JIRA_ISSUE_TYPE to one of: "
                  f"{', '.join(types)}")  # fmt: skip
            return
        rows = await jira.missing(seed.TASKS)
        if not rows:
            await jira.reset(seed.TASKS)
            print(f"All {len(seed.TASKS)} tickets already exist in {project}. They are back to the starting plan.")
            return
        print(f"Site:    {settings.jira_base_url}\nAccount: {me.json().get('displayName')}\nProject: {project}, {found.json().get('name')}")
        print(f"This creates {len(rows)} sample tickets there. It changes no other ticket.")
        answer = await asyncio.to_thread(input, f"Type {project} to continue: ")
        if answer.strip() != project:
            print("Stopped. Nothing was created.")
            return
        for number, row in enumerate(rows, 1):
            print(f"  {number} of {len(rows)}: {await jira.add(row)}  {row[1]}")
        print("Done. Start the app to use them.")
    except ConnectorError as error:
        print(f"Stopped: {error}. Fix this and run the script again.")
    finally:
        await client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
