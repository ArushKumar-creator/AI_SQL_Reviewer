"""
ui
---
Local UI for the AI Data Project Reviewer.

Modules:
    safety      Path validation, exclusions, and scan bounds
    detection   Technology detection and file routing
    sources     Where a project comes from (local now; GitHub/Databricks later)

Launch the interface with:

    python -m streamlit run ui/streamlit_app.py

The UI renders; it does not decide. Review logic lives in .claude/skills/ and
the orchestration in reviewer.py.
"""
