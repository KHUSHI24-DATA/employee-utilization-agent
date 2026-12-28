# Planning guides (fictional samples)

Five sample guides for the planning assistant to search and cite. They contain no real company policy.

| Guide | Who can search it |
|---|---|
| Workload planning policy | Everyone |
| Handoff guide | Everyone |
| Team member guide | Everyone |
| Matching guide | Resource manager |
| Team lead guide | Team lead |

Each `### § x.y` section becomes one searchable part. There is deliberately no guidance on overtime pay, so the assistant must say that it has no answer.
The `docs` folder holds the text that the assistant searches. The `files` folder holds the PDF and Word copies that the app shows.

After changing a guide, run both of these in the backend folder:

```bash
uv run python -m scripts.build_index
uv run --group guides python -m scripts.build_guide_files
```
