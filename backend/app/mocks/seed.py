"""Starting data for the practice systems. Every company, person and record is fictional."""

TEAMS = ("Data engineering", "Analytics", "Cloud support", "Quality")

# person_id, name, title, team, office, main skill, skills with level 1 to 3, hours in a full week
PEOPLE = [
    ("P-101", "Elena Marsh", "Senior Data Engineer", "Data engineering", "Chicago", "SQL", {"SQL": 3, "Pipelines": 3}, 40),
    ("P-102", "Owen Clarke", "Data Engineer", "Data engineering", "London", "SQL", {"SQL": 3, "Dashboards": 1}, 40),
    ("P-103", "Rahul Nair", "Data Engineer", "Data engineering", "Bengaluru", "SQL", {"SQL": 3, "Pipelines": 2}, 40),
    ("P-104", "Grace Lin", "Analytics Lead", "Analytics", "Chicago", "Dashboards", {"Dashboards": 3, "SQL": 1}, 40),
    ("P-105", "Tom Hughes", "Forecasting Analyst", "Analytics", "London", "Forecasting", {"Forecasting": 3, "Dashboards": 2}, 40),
    ("P-106", "Meera Joshi", "BI Developer", "Analytics", "Bengaluru", "Dashboards", {"Dashboards": 3}, 40),
    ("P-107", "Marcus Reed", "Senior Cloud Engineer", "Cloud support", "Chicago", "Cloud", {"Cloud": 3}, 40),
    ("P-108", "Sophie Bell", "Cloud Engineer", "Cloud support", "London", "Cloud", {"Cloud": 3}, 40),
    ("P-109", "Ananya Rao", "Cloud Engineer", "Cloud support", "Bengaluru", "Cloud", {"Cloud": 2}, 40),
    ("P-110", "Daniel Ortiz", "QA Lead", "Quality", "Chicago", "Testing", {"Testing": 3}, 40),
    ("P-111", "Luke Barnes", "QA Engineer", "Quality", "London", "Testing", {"Testing": 2}, 40),
    ("P-112", "Kavya Menon", "QA Engineer", "Quality", "Bengaluru", "Testing", {"Testing": 3}, 40),
]  # fmt: skip

CONTRACTOR = ("P-113", "Nina Park", "Contract Cloud Engineer", "Cloud support", "London", "Cloud", {"Cloud": 3}, 40)

# task_id, name, skill, lowest level, hours, owner, urgent, fixed
TASKS = [
    ("T-201", "Month end load fix", "SQL", 2, 20, "P-101", True, False),
    ("T-202", "Customer pipeline", "Pipelines", 2, 18, "P-101", False, False),
    ("T-203", "Weekly report queries", "SQL", 2, 14, "P-101", False, False),
    ("T-204", "Finance data checks", "SQL", 2, 22, "P-102", False, False),
    ("T-205", "Archive cleanup", "SQL", 2, 14, "P-103", False, False),
    ("T-206", "Sales dashboard", "Dashboards", 2, 24, "P-104", False, False),
    ("T-207", "Leadership scorecard", "Dashboards", 2, 14, "P-104", False, False),
    ("T-208", "Ad hoc requests", "Dashboards", 2, 10, "P-104", False, False),
    ("T-209", "Demand forecast", "Forecasting", 2, 32, "P-105", False, False),
    ("T-210", "Survey dashboard", "Dashboards", 2, 16, "P-106", False, False),
    ("T-211", "Server migration", "Cloud", 2, 22, "P-107", False, False),
    ("T-212", "Cloud cost review", "Cloud", 2, 16, "P-107", False, False),
    ("T-213", "On call cover", "Cloud", 2, 12, "P-107", False, True),
    ("T-214", "Access cleanup", "Cloud", 2, 34, "P-108", False, False),
    ("T-215", "Patch updates", "Cloud", 2, 36, "P-109", False, False),
    ("T-216", "Release testing", "Testing", 2, 30, "P-110", False, False),
    ("T-217", "Regression checks", "Testing", 2, 18, "P-111", False, False),
    ("T-218", "Test scripts", "Testing", 2, 12, "P-112", False, False),
    ("T-301", "New KPI dashboard", "Dashboards", 2, 12, None, False, False),
    ("T-302", "Test automation setup", "Testing", 3, 16, None, False, False),
    ("T-303", "Cloud security review", "Cloud", 3, 24, None, False, False),
]

# Who the practice agency would send for each skill, if temporary help is approved.
CONTRACTORS = {
    "Cloud": CONTRACTOR,
    "SQL": ("P-114", "Leo Grant", "Contract Data Engineer", "Data engineering", "London", "SQL", {"SQL": 3}, 40),
    "Dashboards": ("P-115", "Iris Cole", "Contract BI Developer", "Analytics", "London", "Dashboards", {"Dashboards": 3}, 40),
    "Testing": ("P-116", "Omar Diaz", "Contract QA Engineer", "Quality", "London", "Testing", {"Testing": 3}, 40),
}

LATE_REQUEST = ("T-304", "Audit data extract", "SQL", 2, 10, None, False, False)

# person_id, hours away this week
AWAY: list[tuple[str, float]] = []
