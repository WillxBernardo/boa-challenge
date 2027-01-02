#!/usr/bin/env python3
"""Analyze the Phase 1 outputs: project ranking (Q1), characteristics of the
top projects (Q1.1 and Q1.2) and problem types (Q2).

Writes tables to results/, figures to figures/ and a summary to RESULTS.md.
Interpretations written by hand in RESULTS.md are kept when the script runs again.

Usage:
    python analysis/analyze_phase1.py --input data/raw/<Query 1 output> \
        --metadata data/raw/<project metadata output>
"""

import argparse
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "results"
FIGURES_DIR = ROOT / "figures"
REPORT = ROOT / "RESULTS.md"

OUTPUT_LINE = re.compile(r"^(\w+)\[(.*)\] = (.*)$")
METADATA_LINE = re.compile(r"^(\w+)\[([^\]]*)\](?:\[(\d+)\])? = (.*)$")
OUTPUT_NAMES = ("count_revisions", "count_fix", "categories", "coverage")
TOP_N = 10
DEFAULT_MIN_COMMITS = 50

MAX_DESCRIPTION = 80

BAR_COLOR = "#257de0"
TEXT_COLOR = "#191919"
MUTED_COLOR = "#666666"
AXIS_COLOR = "#c3c2b7"
BACKGROUND = "#ffffff"

PLACEHOLDER = "_Interpretation pending._"
INTERPRETATION = re.compile(
    r"<!-- interpretation:(\w+) -->\n(.*?)\n<!-- /interpretation -->", re.DOTALL
)


# Input


def parse_output(path):
    """Return one {key: value} dictionary per output variable of the query."""
    outputs = {name: {} for name in OUTPUT_NAMES}
    with path.open(encoding="utf-8") as lines:
        for number, line in enumerate(lines, start=1):
            line = line.rstrip("\r\n")
            if not line:
                continue
            match = OUTPUT_LINE.match(line)
            if not match or match[1] not in outputs:
                raise ValueError(f"line {number}: unexpected content: {line[:80]!r}")
            name, key, value = match.groups()
            if key in outputs[name]:
                raise ValueError(f"line {number}: repeated key {name}[{key}]")
            try:
                outputs[name][key] = int(value)
            except ValueError:
                raise ValueError(f"line {number}: {value!r} is not an integer") from None

    missing = [name for name, values in outputs.items() if not values]
    if missing:
        raise ValueError(f"no lines found for: {', '.join(missing)}")
    return outputs


def parse_metadata(path):
    """Return one {field: values} dictionary per project."""
    metadata = {}
    with path.open(encoding="utf-8") as lines:
        for number, line in enumerate(lines, start=1):
            line = line.rstrip("\r\n")
            if not line:
                continue
            match = METADATA_LINE.match(line)
            if not match:
                raise ValueError(f"line {number}: unexpected content: {line[:80]!r}")
            field, url, year, value = match.groups()
            project = metadata.setdefault(
                url, {"language": [], "topic": [], "description": [],
                      "created_year": [], "commits_by_year": {}})
            if field not in project:
                raise ValueError(f"line {number}: unknown field {field!r}")
            if field == "commits_by_year":
                project[field][int(year)] = int(value)
            else:
                project[field].append(value.strip())
    return metadata


# Tables


def build_projects(outputs):
    """Join both counters; projects without fixing commits get zero."""
    projects = pd.DataFrame({
        "fix_commits": pd.Series(outputs["count_fix"]),
        "total_commits": pd.Series(outputs["count_revisions"]),
    })
    if projects["total_commits"].isna().any():
        raise ValueError("some projects have fixing commits but no total")
    projects = projects.fillna(0).astype(int)
    projects["fix_rate"] = projects["fix_commits"] / projects["total_commits"]
    return projects.rename_axis("project_url").reset_index()


def rank_absolute(projects):
    return projects.sort_values(
        ["fix_commits", "project_url"], ascending=[False, True]
    ).head(TOP_N)


def rank_by_rate(projects, min_commits):
    """Ties are broken by the number of fixing commits."""
    eligible = projects[projects["total_commits"] >= min_commits]
    return eligible.sort_values(
        ["fix_rate", "fix_commits", "project_url"], ascending=[False, False, True]
    ).head(TOP_N)


def build_categories(outputs, fixes):
    table = pd.DataFrame(outputs["categories"].items(), columns=["category", "fix_commits"])
    table["share_of_fixes"] = table["fix_commits"] / fixes
    return table.sort_values(["fix_commits", "category"], ascending=[False, True])


def build_coverage(outputs, fixes):
    counts = [outputs["coverage"].get(k, 0) for k in ("categorized", "uncategorized")]
    if sum(counts) != fixes:
        raise ValueError(
            f"coverage adds up to {sum(counts)}, but there are {fixes} fixing commits"
        )
    table = pd.DataFrame({"group": ["categorized", "uncategorized"], "fix_commits": counts})
    table["share_of_fixes"] = table["fix_commits"] / fixes
    return table


def build_characteristics(metadata, absolute):
    """Return one row per top project, in ranking order."""
    if set(metadata) != set(absolute["project_url"]):
        raise ValueError(
            "the projects differ from the top projects by number of fixing commits; "
            "update the list in queries/project_metadata.boa and run it again"
        )
    rows = []
    for project in absolute.itertuples():
        fields = metadata[project.project_url]
        years = fields["commits_by_year"]
        if sum(years.values()) != project.total_commits:
            raise ValueError(f"commits per year do not add up for {project.project_url}")
        rows.append({
            "project_url": project.project_url,
            "description": " ".join(fields["description"]),
            "topics": "; ".join(sorted(fields["topic"])),
            "languages": "; ".join(sorted(fields["language"])),
            "language_count": len(fields["language"]),
            "created_year": " ".join(fields["created_year"]),
            "first_commit_year": min(years),
            "last_commit_year": max(years),
        })
    return pd.DataFrame(rows)


def compare_languages(characteristics):
    """Return the number of top projects that use each language."""
    languages = characteristics["languages"].str.split("; ").explode()
    counts = languages.value_counts().rename_axis("language").reset_index(name="projects")
    return counts.sort_values(["projects", "language"], ascending=[False, True])


# Figures


def project_name(url):
    return url.removeprefix("https://github.com/")


def category_name(key):
    return key[0].upper() + key[1:]


def plot_bars(labels, values, notes, title, subtitle, xlabel, path, percent=False):
    """Save a horizontal bar chart, with the first row at the top."""
    fig, ax = plt.subplots(figsize=(10, 5.5), facecolor=BACKGROUND, layout="constrained")
    ax.set_facecolor(BACKGROUND)
    positions = range(len(labels))
    ax.barh(positions, values, height=0.6, color=BAR_COLOR)
    ax.set_yticks(positions, labels)
    ax.invert_yaxis()
    for position, value, note in zip(positions, values, notes):
        ax.annotate(note, (value, position), xytext=(5, 0), textcoords="offset points",
                    va="center", fontsize=9, color=TEXT_COLOR)

    ax.set_xlim(0, max(values) * 1.25)
    if percent:
        ax.set_xticks([0, 0.25, 0.5, 0.75, 1])
    ax.xaxis.set_major_formatter(
        FuncFormatter(lambda x, _: f"{x:.0%}" if percent else f"{x:,.0f}")
    )
    ax.set_xlabel(xlabel, color=MUTED_COLOR)
    ax.tick_params(axis="x", colors=MUTED_COLOR, length=0)
    ax.tick_params(axis="y", colors=TEXT_COLOR, length=0)
    ax.spines[["top", "right", "bottom"]].set_visible(False)
    ax.spines["left"].set_color(AXIS_COLOR)
    fig.suptitle(title, x=0.01, ha="left", fontsize=13, fontweight="bold", color=TEXT_COLOR)
    ax.set_title(subtitle, loc="left", fontsize=10, color=MUTED_COLOR, pad=10)
    fig.savefig(path, dpi=150, facecolor=BACKGROUND)
    plt.close(fig)


def draw_figures(absolute, rate, categories, coverage, min_commits):
    plot_bars(
        [project_name(u) for u in absolute["project_url"]], list(absolute["fix_commits"]),
        [f"{r.fix_commits:,} ({r.fix_rate:.0%})" for r in absolute.itertuples()],
        f"Top {TOP_N} projects by number of fixing commits",
        "In parentheses: share of the project's commits", "Fixing commits",
        FIGURES_DIR / "q1_top10_absolute.png",
    )
    plot_bars(
        [project_name(u) for u in rate["project_url"]], list(rate["fix_rate"]),
        [f"{r.fix_rate:.1%} ({r.fix_commits:,} of {r.total_commits:,})"
         for r in rate.itertuples()],
        f"Top {TOP_N} projects by share of fixing commits",
        f"Projects with at least {min_commits:,} commits", "Fixing commits / total commits",
        FIGURES_DIR / "q1_top10_rate.png", percent=True,
    )
    plot_bars(
        [category_name(c) for c in categories["category"]], list(categories["fix_commits"]),
        [f"{r.fix_commits:,} ({r.share_of_fixes:.1%})" for r in categories.itertuples()],
        "Problem types named in fixing commits",
        f"{coverage['share_of_fixes'].iloc[1]:.1%} of fixing commits name none of these types. "
        "A commit may count in several.",
        "Fixing commits", FIGURES_DIR / "q2_categories.png",
    )


# Report


def markdown_table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + " --- |" * len(headers)]
    return "\n".join(lines + ["| " + " | ".join(row) + " |" for row in rows])


def ranking_table(ranking):
    return markdown_table(
        ["#", "Project", "Fixing commits", "Total commits", "Fix rate"],
        [[str(i), f"[{project_name(r.project_url)}]({r.project_url})", f"{r.fix_commits:,}",
          f"{r.total_commits:,}", f"{r.fix_rate:.1%}"]
         for i, r in enumerate(ranking.itertuples(), start=1)],
    )


def read_interpretations():
    if not REPORT.is_file():
        return {}
    return dict(INTERPRETATION.findall(REPORT.read_text(encoding="utf-8")))


def characteristics_table(characteristics):
    def shorten(text):
        text = text.replace("|", "\\|")
        return text if len(text) <= MAX_DESCRIPTION else text[:MAX_DESCRIPTION].rstrip() + "..."

    return markdown_table(
        ["Project", "Description", "Topics", "Languages", "Created", "Commits from", "To"],
        [[project_name(r.project_url), shorten(r.description) or "None", r.topics or "None",
          r.languages.replace("; ", ", "), r.created_year, str(r.first_commit_year),
          str(r.last_commit_year)] for r in characteristics.itertuples()],
    )


def write_report(source, projects, absolute, rate, characteristics, languages,
                 categories, coverage, min_commits):
    written = read_interpretations()

    def interpretation(key):
        text = written.get(key, PLACEHOLDER)
        return f"<!-- interpretation:{key} -->\n{text}\n<!-- /interpretation -->"

    fixes = projects["fix_commits"].sum()
    commits = projects["total_commits"].sum()
    eligible = (projects["total_commits"] >= min_commits).sum()
    covered, uncovered = coverage["share_of_fixes"]
    emphasis = (
        "Most fixing commits are therefore generic with respect to this taxonomy: "
        "their messages do not declare a type. "
        if uncovered > 0.5 else ""
    )
    category_rows = [
        [category_name(r.category), f"{r.fix_commits:,}", f"{r.share_of_fixes:.1%}"]
        for r in categories.itertuples()
    ]
    coverage_rows = [
        [r.group.capitalize(), f"{r.fix_commits:,}", f"{r.share_of_fixes:.1%}"]
        for r in coverage.itertuples()
    ]

    total = len(characteristics)
    shared = languages[languages["projects"] == total]["language"]
    language_rows = [
        [str(count), ", ".join(group["language"])]
        for count, group in sorted(languages.groupby("projects"), reverse=True)
    ]

    REPORT.write_text(f"""# Results

Generated by `analysis/analyze_phase1.py` from `{source}`. Tables and figures are replaced on each run. Text between the interpretation markers is kept.

| Measure | Value |
| --- | --- |
| Projects with at least one commit | {len(projects):,} |
| Projects with at least one fixing commit | {(projects["fix_commits"] > 0).sum():,} |
| Total commits | {commits:,} |
| Fixing commits | {fixes:,} ({fixes / commits:.1%}) |

## Validation of fix detection

{interpretation("detection_check")}

## Q1: Project ranking

> From the selected projects, what are the top 10 that have the most commits on fixing bugs, issues, and vulnerabilities?

The ranking by number of fixing commits answers this question. The ranking by share complements it.

### By number of fixing commits

{ranking_table(absolute)}

![Top projects by number of fixing commits](figures/q1_top10_absolute.png)

{interpretation("q1_absolute")}

### By share of fixing commits

Only projects with at least {min_commits:,} commits are ranked ({eligible:,} projects).

{ranking_table(rate)}

![Top projects by share of fixing commits](figures/q1_top10_rate.png)

{interpretation("q1_rate")}

## Q1.1: Common characteristics

> What are their common characteristics?

The attributes come from the project metadata in the dataset. "Created" is the year recorded for the repository, and the last two columns are the years of its first and last commits.

{characteristics_table(characteristics)}

Languages used by all {total} projects: {", ".join(shared) or "none"}.

{interpretation("q1_1_common")}

## Q1.2: Differences

> Is there anything that all the top projects don't have in common?

{markdown_table(["Number of projects", "Languages"], language_rows)}

{interpretation("q1_2_differences")}

## Q2: Problem types

> Analyze the commits from all projects and identify the most common types of issues, vulnerabilities, and bugs.

{markdown_table(["Category", "Fixing commits", "Share of fixing commits"], category_rows)}

![Problem types named in fixing commits](figures/q2_categories.png)

### Coverage

{markdown_table(["Group", "Fixing commits", "Share of fixing commits"], coverage_rows)}

Coverage is {covered:.1%}: the share of fixing commits that match at least one category. {emphasis}

{interpretation("q2_categories")}

## Pending

The following questions about the top projects depend on Phase 2 and are not answered yet:

| Question | Statement |
| --- | --- |
| 1.3 | Do any of those projects have incivil commits? By incivil comments, we mean commit messages containing offensive, rude, or hostile language (e.g., as detected by a toxicity classifier or manual review). |
| 1.4 | Regarding the CFGs of those projects, is the depth of the CFG correlated in any way to the existence of bugs, vulnerabilities, and issues? |

## Decisions and limitations

- **Minimum number of commits:** the ranking by share requires at least {min_commits:,} commits, so that very small projects do not dominate it. The threshold is set with `--min-commits`.
- **Broad category labels:** a CWE label names the weakness closest to the keywords, not a confirmed weakness. "Security (umbrella)" covers several CWEs, and "Code quality (non-CWE)" is not a security weakness.
- **Overlapping categories:** a commit counts in every category whose keywords appear in its message, so the categories add up to more than the number of categorized commits.
- **Low coverage is expected:** categories are assigned by keyword, so a fix is categorized only when its message names the problem. The distribution describes declared problems, not all problems fixed.
- **Forks and mirrors are not merged:** copies of the same software are ranked as separate projects.
""".replace(" \n", "\n"), encoding="utf-8")


def parse_args():
    parser = argparse.ArgumentParser(description="Analyze the Phase 1 outputs.")
    parser.add_argument("--input", type=Path, required=True,
                        help="output of Query 1, in data/raw/")
    parser.add_argument("--metadata", type=Path, required=True,
                        help="output of the project metadata query, in data/raw/")
    parser.add_argument("--min-commits", type=int, default=DEFAULT_MIN_COMMITS,
                        help="minimum commits for the ranking by share (default: %(default)s)")
    args = parser.parse_args()
    if args.min_commits < 1:
        parser.error("--min-commits must be at least 1")
    return args


def main():
    args = parse_args()
    try:
        outputs = parse_output(args.input)
        projects = build_projects(outputs)
        fixes = int(projects["fix_commits"].sum())
        categories = build_categories(outputs, fixes)
        coverage = build_coverage(outputs, fixes)
    except (OSError, ValueError) as error:
        print(f"error: {args.input}: {error}", file=sys.stderr)
        return 1
    absolute = rank_absolute(projects)
    try:
        characteristics = build_characteristics(parse_metadata(args.metadata), absolute)
    except (OSError, ValueError) as error:
        print(f"error: {args.metadata}: {error}", file=sys.stderr)
        return 1
    languages = compare_languages(characteristics)
    rate = rank_by_rate(projects, args.min_commits)
    if rate.empty:
        print(f"error: no project has {args.min_commits} commits or more", file=sys.stderr)
        return 1

    RESULTS_DIR.mkdir(exist_ok=True)
    FIGURES_DIR.mkdir(exist_ok=True)
    for name, table in {
        "q1_top10_absolute": absolute,
        "q1_top10_rate": rate,
        "q1_1_characteristics": characteristics,
        "q1_2_languages": languages,
        "q2_categories": categories,
        "q2_coverage": coverage,
    }.items():
        table.to_csv(RESULTS_DIR / f"{name}.csv", index=False, float_format="%.4f")
    draw_figures(absolute, rate, categories, coverage, args.min_commits)
    write_report(args.input.name, projects, absolute, rate, characteristics, languages,
                 categories, coverage, args.min_commits)

    print(f"{len(projects):,} projects, {fixes:,} fixing commits, "
          f"coverage {coverage['share_of_fixes'].iloc[0]:.1%}")
    print("wrote results/, figures/ and RESULTS.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
