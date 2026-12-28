#!/bin/bash
# Connects the Employee utilization demo to your own Jira, then starts the app.
app="$(cd "$(dirname "$0")" && pwd)"
[ -f "$app/.env" ] || { echo "I cannot find $app/.env"; exit 1; }
if (exec 3<>/dev/tcp/127.0.0.1/8001) 2>/dev/null; then
  echo "The app is still running. Go to its terminal, press Ctrl+C, then run this again."
  exit 1
fi

echo "Answer 3 questions about YOUR OWN Jira. Press Enter after each one."
echo
read -rp "1. Address of your UT space (copy it from the browser): " site
key=$(echo "$site" | sed -nE 's#.*/projects/([A-Za-z0-9_]+).*#\1#p')
site=$(echo "$site" | sed -E 's#^ *(https?://)?##; s#[/ ].*##')
[[ "$site" == *.atlassian.net ]] || { echo "This must contain .atlassian.net. Nothing was changed."; exit 1; }
[ -n "$key" ] || { echo "Open the space first, then copy the full address. Nothing was changed."; exit 1; }
read -rp "2. Your own email: " email
read -rsp "3. Your token (it stays hidden, paste it and press Enter): " token
echo
key=$(echo "${key^^}" | tr -d ' '); email=$(echo "$email" | tr -d ' '); token=$(echo "$token" | tr -d ' \r')
[ -n "$key" ] && [ -n "$email" ] && [ -n "$token" ] || { echo "An answer was empty. Nothing was changed."; exit 1; }

sed -i -E '/^(PROJECTS_BACKEND|JIRA_BASE_URL|JIRA_EMAIL|JIRA_API_TOKEN|UTILIZATION_JIRA_PROJECT)=/d' "$app/.env"
{
  echo
  echo "PROJECTS_BACKEND=jira"
  echo "JIRA_BASE_URL=https://$site"
  echo "JIRA_EMAIL=$email"
  echo "JIRA_API_TOKEN=$token"
  echo "UTILIZATION_JIRA_PROJECT=$key"
} >> "$app/.env"
echo
echo "Saved. Now checking Jira. Continue only if Account shows YOUR name."
echo
cd "$app/backend" || exit 1
PYTHONUNBUFFERED=1 uv run python -m scripts.setup_jira | tee /tmp/jira_setup.txt
if ! grep -qE "Done\. Start the app|tickets already exist" /tmp/jira_setup.txt; then
  sed -i "s/^PROJECTS_BACKEND=.*/PROJECTS_BACKEND=mock/" "$app/.env"
  echo "Jira is not connected, so the app will use practice data."
fi
echo
echo "Starting the app. Keep this window open."
exec uv run uvicorn app.main:app --port 8001
