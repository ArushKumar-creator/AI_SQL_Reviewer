"""
ui/streamlit_app.py
---
AI Data Project Reviewer — local project selection and discovery.

Run with:

    python -m streamlit run ui/streamlit_app.py

Milestone 1 scope: choose a local project, detect which technologies it uses,
count and route the reviewable files, and pick a review scope. It performs no
review of its own and calls no external service.

This layer renders. It does not decide. Every classification shown here comes
from ui.detection; routing to a review skill comes from the skill definitions
in .claude/skills/. Duplicating those judgements in the UI would let the two
drift apart.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Allow `python -m streamlit run ui/streamlit_app.py` from the repo root.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ui import detection, safety, sources  # noqa: E402

SKILLS_DIR = REPO_ROOT / ".claude" / "skills"

SCOPES = {
    "Full project": "all",
    "SQL only": "sql",
    "dbt only": "dbt",
    "PySpark only": "pyspark",
}

STATUS_ICON = {"yes": "🟢", "likely": "🟡", "no": "⚪"}
STATUS_WORD = {"yes": "Detected", "likely": "Likely", "no": "Not found"}


# -- Page setup ----------------------------------------------------------------

st.set_page_config(
    page_title="AI Data Project Reviewer",
    page_icon="🔍",
    layout="wide",
)

st.markdown(
    """
    <style>
      .block-container { padding-top: 2.2rem; max-width: 1400px; }
      div[data-testid="stMetricValue"] { font-size: 2rem; }
      .tech-card {
          border: 1px solid rgba(128,128,128,.25);
          border-radius: 12px; padding: 1rem 1.1rem; height: 100%;
      }
      .tech-card h4 { margin: 0 0 .35rem 0; font-size: 1.05rem; }
      .tech-card p  { margin: 0; font-size: .85rem; opacity: .7; line-height: 1.45; }
      .pill {
          display: inline-block; font-size: .7rem; font-weight: 700;
          letter-spacing: .06em; text-transform: uppercase;
          padding: .18rem .5rem; border-radius: 5px; margin-bottom: .55rem;
      }
      .pill-yes    { background: rgba(74,222,128,.16);  color: #16a34a; }
      .pill-likely { background: rgba(251,191,36,.18);  color: #b45309; }
      .pill-no     { background: rgba(128,128,128,.14); color: #6b7280; }
    </style>
    """,
    unsafe_allow_html=True,
)


def init_state() -> None:
    st.session_state.setdefault("root", None)
    st.session_state.setdefault("browse_at", str(Path.home()))
    st.session_state.setdefault("recents", [])
    st.session_state.setdefault("profile", None)


init_state()


def select_project(path: Path) -> None:
    """Set the active project and profile it."""
    try:
        source = sources.LocalDirectorySource(path)
    except ValueError as exc:
        st.session_state["profile"] = None
        st.session_state["root"] = None
        st.error(str(exc))
        return

    project = source.materialise()
    st.session_state["root"] = str(project.root)

    recents = [r for r in st.session_state["recents"] if r != str(project.root)]
    st.session_state["recents"] = [str(project.root), *recents][:6]

    with st.spinner(f"Scanning {project.label}…"):
        st.session_state["profile"] = detection.profile_project(project.root)


# -- Sidebar: project selection -------------------------------------------------

with st.sidebar:
    st.markdown("### Project source")

    source_labels = ["Local folder"] + [f"{s.label} (planned)" for s in sources.PLANNED_SOURCES]
    chosen_source = st.radio("Source", source_labels, index=0, label_visibility="collapsed")

    if chosen_source != "Local folder":
        planned = next(
            s for s in sources.PLANNED_SOURCES if chosen_source.startswith(s.label)
        )
        st.info(f"**Not implemented yet.**\n\n{planned.note}")
        st.caption(
            "The scanner takes a folder path, so any source that can produce one "
            "plugs in without touching detection or review."
        )
    else:
        st.markdown("#### Enter a path")
        typed = st.text_input(
            "Project folder",
            value=st.session_state["root"] or "",
            placeholder=r"C:\path\to\your\project",
            label_visibility="collapsed",
        )
        if st.button("Scan this folder", type="primary", use_container_width=True):
            select_project(Path(typed))

        if st.button("Use this repository", use_container_width=True):
            select_project(REPO_ROOT)

        st.divider()

        st.markdown("#### Or browse")
        here = Path(st.session_state["browse_at"])
        if not here.is_dir():
            here = Path.home()
            st.session_state["browse_at"] = str(here)

        st.caption(f"📂 {here}")

        nav_up, nav_pick = st.columns(2)
        with nav_up:
            if st.button("⬆ Up", use_container_width=True, disabled=here.parent == here):
                st.session_state["browse_at"] = str(here.parent)
                st.rerun()
        with nav_pick:
            if st.button("✓ Select", type="primary", use_container_width=True):
                select_project(here)

        try:
            subdirs = sorted(
                (d for d in here.iterdir() if d.is_dir() and not safety.is_excluded_dir(d)),
                key=lambda d: d.name.lower(),
            )[:40]
        except (PermissionError, OSError):
            subdirs = []
            st.caption("Cannot read this folder.")

        for d in subdirs:
            if st.button(f"📁 {d.name}", key=f"nav_{d}", use_container_width=True):
                st.session_state["browse_at"] = str(d)
                st.rerun()

        if st.session_state["recents"]:
            st.divider()
            st.markdown("#### Recent")
            for r in st.session_state["recents"]:
                if st.button(Path(r).name or r, key=f"rec_{r}", use_container_width=True):
                    select_project(Path(r))


# -- Header --------------------------------------------------------------------

st.title("🔍 AI Data Project Reviewer")
st.caption(
    "Reviews SQL, dbt models, and PySpark jobs against written engineering "
    "checklists. Read-only — nothing in a scanned project is ever modified."
)

profile: detection.ProjectProfile | None = st.session_state["profile"]

if profile is None:
    st.info("**Choose a project folder in the sidebar to begin.**")

    a, b, c = st.columns(3)
    with a:
        st.markdown("#### 1 · Select")
        st.caption("Point at any local folder — type a path, browse to it, or scan this repository.")
    with b:
        st.markdown("#### 2 · Detect")
        st.caption("Finds SQL, dbt models, and PySpark jobs, and reports the evidence for each.")
    with c:
        st.markdown("#### 3 · Choose scope")
        st.caption("Review everything, or narrow to one technology.")

    st.divider()
    st.markdown("##### What it will not do")
    st.markdown(
        "- Write to, move, or delete anything in the scanned project\n"
        "- Import or run any of the project's code — files are read as text only\n"
        "- Run the project's tests, which would execute its code\n"
        "- Open credential-shaped files such as `.env`, `*.pem`, or `*.key`"
    )
    st.stop()


# -- Project summary -----------------------------------------------------------

counts = profile.counts()

st.markdown(f"### 📁 {profile.name}")
st.caption(f"`{profile.root}`")

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Reviewable files", counts["total"])
m2.metric("SQL", counts["sql"])
m3.metric("dbt models", counts["dbt"])
m4.metric("PySpark", counts["pyspark"])
m5.metric("Likely fixtures", counts["fixtures"])

if profile.warnings:
    with st.expander(f"⚠️ {len(profile.warnings)} scan warning(s) — counts may be incomplete"):
        for warning in profile.warnings:
            st.write(f"- {warning}")

st.divider()


# -- Detected technologies -----------------------------------------------------

st.markdown("### Detected technologies")
st.caption(
    "Status is evidence-based. **Detected** means a definitive marker was found; "
    "**Likely** means suggestive but inconclusive."
)

for column, (label, status, evidence) in zip(st.columns(3), profile.technologies()):
    with column:
        st.markdown(
            f"""
            <div class="tech-card">
              <span class="pill pill-{status}">{STATUS_WORD[status]}</span>
              <h4>{STATUS_ICON[status]} {label}</h4>
              <p>{evidence}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

if not profile.has_dbt_project and profile.has_dbt_like_models:
    st.warning(
        "**No `dbt_project.yml` found.** There is a `models/` folder with SQL in it, so those "
        "files are routed to the dbt reviewer — but without a manifest this is an inference, "
        "not a confirmed dbt project."
    )

st.divider()


# -- Review scope --------------------------------------------------------------

st.markdown("### Choose a review scope")

scope_column, detail_column = st.columns([1, 2])

with scope_column:
    available = {
        "Full project": counts["total"],
        "SQL only": counts["sql"],
        "dbt only": counts["dbt"],
        "PySpark only": counts["pyspark"],
    }
    options = [f"{label} ({n})" for label, n in available.items()]
    picked = st.radio("Scope", options, index=0, label_visibility="collapsed")
    scope_label = picked.rsplit(" (", 1)[0]
    scope_value = SCOPES[scope_label]
    scope_count = available[scope_label]

with detail_column:
    if scope_count == 0:
        st.warning(f"No files match **{scope_label}** in this project.")
    else:
        st.success(f"**{scope_count} file(s)** selected for review — scope `{scope_value}`.")

    key_present = bool(__import__("os").environ.get("ANTHROPIC_API_KEY"))
    if key_present:
        st.caption("An `ANTHROPIC_API_KEY` is present in the environment.")
    else:
        st.info(
            "**No `ANTHROPIC_API_KEY` in the environment**, so running a review is disabled. "
            "Discovery, detection, and routing above all work without one."
        )

    st.button(
        f"▶ Run {scope_label} review",
        type="primary",
        disabled=True,
        help="Review execution arrives in the next milestone.",
    )

st.divider()


# -- File table ----------------------------------------------------------------

st.markdown("### Files and routing")

selected = profile.files if scope_value == "all" else profile.of(scope_value)

if not selected:
    st.caption("Nothing to show for this scope.")
else:
    show_fixtures = st.checkbox("Include likely fixture files", value=True)
    rows = selected if show_fixtures else [f for f in selected if not f.is_fixture_guess]

    st.dataframe(
        [
            {
                "File": f.rel,
                "Technology": f.technology,
                "Review skill": f.skill,
                "Likely fixture": "yes" if f.is_fixture_guess else "",
                "Companion YAML": f.companion.name if f.companion else "",
                "KB": f.size_kb,
            }
            for f in rows
        ],
        use_container_width=True,
        hide_index=True,
    )

    if any(f.is_fixture_guess for f in rows):
        st.caption(
            "**Fixture detection is a guess** based on filename patterns such as `sample_` "
            "or `example_`. In this repository the review-loop skill names its fixtures "
            "explicitly; an external project cannot be known that way."
        )

if profile.harness:
    with st.expander(f"🧪 {len(profile.harness)} test-harness file(s) — detected, not reviewed"):
        st.caption(
            "These use PySpark but are the test scaffolding rather than the code under test. "
            "Reviewing them would produce findings about the tests themselves. The review-loop "
            "skill skips them for the same reason."
        )
        st.dataframe(
            [{"File": f.rel, "Why skipped": "test harness", "KB": f.size_kb} for f in profile.harness],
            use_container_width=True,
            hide_index=True,
        )

with st.expander("Review skills available"):
    st.caption(f"Loaded from `{SKILLS_DIR.relative_to(REPO_ROOT).as_posix()}`")
    for skill_dir in sorted(SKILLS_DIR.iterdir()) if SKILLS_DIR.is_dir() else []:
        definition = skill_dir / "SKILL.md"
        if definition.is_file():
            kb = round(definition.stat().st_size / 1024, 1)
            st.write(f"- **{skill_dir.name}** — {kb} KB")
    st.caption(
        "Skills always come from this repository, never from the scanned project — "
        "a reviewed project does not get to supply its own review rules."
    )
