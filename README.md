# Control-Flow Graphs of Bug-Fixing Commits: A Repository Mining Study with Boa

This repository documents a study of commits that fix bugs, vulnerabilities and issues in open-source Java projects. The data is mined with [Boa](https://boalang.org), a language and infrastructure for analyzing software repositories at scale. This document records the methodology, the decisions behind it, the evidence collected and the known limitations. It is updated as each phase is completed.

**Current status:** Phase 0 (dataset selection) and Phase 1 (project ranking, project characteristics and problem types) are complete. The answers to Q1, Q1.1, Q1.2 and Q2 are in [`RESULTS.md`](RESULTS.md).

| Phase | Description | Status |
| --- | --- | --- |
| 0 | Dataset validation and selection | Complete |
| 1 | Project ranking, project characteristics and problem types (Query 1 and project metadata) | Complete |
| 2 | CFG extraction for the selected projects (Query 2) | Pending |
| 3 | Statistical analysis and figures | Pending |
| 4 | Slide deck | Pending |

## 1. Objectives

The study has two objectives:

1. Build a dataset of control-flow graphs (CFGs) from fixing commits, in which each row contains `project_url`, `commit_url`, `commit_message` and the serialized CFG (nodes and edges as strings).
2. Use the mined data to answer the following questions:

| Question | Statement |
| --- | --- |
| 1 | From the selected projects, what are the top 10 that have the most commits on fixing bugs, issues, and vulnerabilities? |
| 1.1 | What are their common characteristics? |
| 1.2 | Is there anything that all the top projects don't have in common? |
| 1.3 | Do any of those projects have incivil commits? By incivil comments, we mean commit messages containing offensive, rude, or hostile language (e.g., as detected by a toxicity classifier or manual review). |
| 1.4 | Regarding the CFGs of those projects, is the depth of the CFG correlated in any way to the existence of bugs, vulnerabilities, and issues? |
| 2 | Analyze the commits from all projects and identify the most common types of issues, vulnerabilities, and bugs. |

## 2. Methodology

### 2.1 Dataset selection (Phase 0)

#### Criteria

Candidate datasets were assessed against three criteria:

- **CFG support:** the dataset must accept queries that call `getcfg`, since the CFG is the central artifact of the study.
- **Language:** Java is preferred, as the conventional language for this kind of study.
- **Feasibility:** smaller versions of the dataset should be available, so that queries can be debugged and completed within the cluster's time limit.

#### Procedure

The same query, [`queries/validation/dataset_verification.boa`](queries/validation/dataset_verification.boa), was submitted to each candidate, and each dataset's statistics page on Boa was consulted. The query counts revisions, revisions whose message matches a fix-related keyword, methods and CFG nodes. Its main purpose was to establish whether `getcfg` is available, which is determined at compilation.

#### Results

| Dataset submitted | Job | Compilation | Execution | Evidence |
| --- | --- | --- | --- | --- |
| 2019 October/GitHub (small) | 113467 | Finished | Error after 3m 12s: `NullPointerException` | [Screenshot](<screenshots/dataset_verification/2019_October_GitHub_(small).png>) |
| 2013 September/SF (small) | 113468 | Error: `no such function getcfg([Method])` | Not reached | [Screenshot](<screenshots/dataset_verification/2013_September_SF_(small).png>) |
| 2021 Aug/Kotlin (small) | 113469 | Finished | Error after 1m 54s: `NullPointerException` | [Screenshot](<screenshots/dataset_verification/2021_Aug_Kotlin_(small).png>) |
| 2022 Jan/Java | 113471 | Killed | Not reached | [Screenshot](screenshots/dataset_verification/2022_Jan_Java.png) |

Assessed against the criteria:

| Dataset | CFG support | Java | Smaller versions | Decision |
| --- | --- | --- | --- | --- |
| 2019 October/GitHub | Yes | Yes | Yes | **Selected** |
| 2021 Aug/Kotlin | Yes | No | Yes | Not selected |
| 2022 Jan/Java | Not established by this job | Yes | No | Not selected |
| 2013 September/SF | No | Not assessed | Yes | Rejected |

#### Decision

**2019 October/GitHub** was selected because it is the only candidate shown to meet all three criteria. The version used depends on the cost of each query:

| Query type | Version | Reason |
| --- | --- | --- |
| Commit-level queries: ranking (Q1), project metadata (Q1.1 and Q1.2) and taxonomy (Q2) | Full | Each completed on the full version in under a minute (Section 2.3) |
| CFG queries that call `getcfg` (Q1.4 and the CFG dataset) | Small for debugging, medium planned for the final run | They traverse the source code, which is far more expensive |

Compilation shows that `getcfg` is available, but no validation job ran to completion, so Phase 0 produced no counts. The runtime errors are addressed in Section 2.2.

### 2.2 Platform constraints

The following constraints were identified during validation and apply to all subsequent queries:

| Constraint | Mitigation |
| --- | --- |
| `getcfg` throws an `IndexOutOfBounds` exception on methods without a body | Guard with `if (len(m.statements) > 0)` |
| `getcfg` throws a `NullPointerException` on some method bodies in specific projects. Boa has no exception handling, so a single failure ends the job | Identify the affected projects and exclude them by id |
| A null commit log causes a `NullPointerException` | Guard with `if (def(rev.log))` |
| Queries that traverse source code exceed the cluster's time limit on full datasets | Use the small and medium versions for CFG queries. Commit-level queries avoid the traversal with `stop` and run on the full version |

The validation query already guards against null logs and empty methods. The `NullPointerException` in jobs 113467 and 113469 is therefore attributed to `getcfg`. Boa reported the failing input keys as `1287859` and `148195302`, respectively. Every excluded project will be reported.

### 2.3 Identification and classification of fixing commits (Phase 1)

Query 1, [`queries/common_categories.boa`](queries/common_categories.boa), reads every commit in the dataset. For each project, it counts all commits and the fixing commits. It also assigns the fixing commits to problem categories.

**Identification of fixing commits.** A commit is a fix when Boa's built-in function `isfixingrevision` returns true for its message. The function is an established method, used in previous studies of the same infrastructure (Campos and Maia, 2018). According to its [source code](https://github.com/boalang/compiler/blob/master/src/java/boa/functions/BoaIntrinsics.java), it searches the lowercase message for the words "fix", "error", "bug" and "issue" and their common inflections. It therefore depends on what developers write, like any method based on messages. The guard `def(node.log)` skips commits without a message.

The counts were compared with those of Soto et al. (2016) and with a broader keyword expression. Both comparisons are reported in [`RESULTS.md`](RESULTS.md). The query with the expression, [`queries/validation/fix_detection_baseline_regex.boa`](queries/validation/fix_detection_baseline_regex.boa), is not the detection method. It is kept only to reproduce the baseline of that comparison.

**Classification by type (Q2).** Boa has no built-in function for the type of problem, so types are assigned by a keyword heuristic. Each category is labeled with the closest entry of the [MITRE CWE](https://cwe.mitre.org) list:

| Category | Keywords (at the start of a word) | Official CWE name |
| --- | --- | --- |
| CWE-476 | npe, nullpointer, null pointer, null check | NULL Pointer Dereference |
| CWE-119/120 | overflow | Improper Restriction of Operations within the Bounds of a Memory Buffer; Classic Buffer Overflow |
| CWE-89/94 | sqli, sql inject, command inject, code inject | SQL Injection; Code Injection |
| CWE-79/352 | xss, cross-site, csrf | Cross-site Scripting; Cross-Site Request Forgery |
| CWE-401 | leak, out of memory, oom | Missing Release of Memory after Effective Lifetime |
| CWE-362 | race, deadlock, concurren, thread | Race Condition |
| CWE-248 | crash, exception | Uncaught Exception |
| CWE-400 | performance, slow, timeout, latency | Uncontrolled Resource Consumption |
| Security (umbrella) | cve-, vulnerab, security, exploit | None: covers several CWEs |
| Code quality (non-CWE) | lint, typo, whitespace, indent, reformat, formatting | None: not a security weakness. The closest entry is the category CWE-398 |

The labels organize the keywords and do not confirm that a weakness existed. A commit belongs to every category it matches, and commits that match none are counted separately.

**Project metadata (Q1.1 and Q1.2).** [`queries/project_metadata.boa`](queries/project_metadata.boa) extracts the description, languages, topics, creation year and commits per year of the top 10 projects. Common and differing characteristics are derived from that table.

**Execution.** Both queries ran on the full version of 2019 October/GitHub, as jobs 113485 (Query 1, [screenshot](screenshots/ranking/02_common_categories.png)) and 113486 (project metadata, [screenshot](screenshots/ranking/03_project_metadata.png)). Their `Revision` handlers end with `stop`, which prevents the visitor from descending into the changed files and their syntax trees.

### 2.4 CFG extraction (planned)

Query 2 will serialize the CFG of each method in the Java files modified by fixing commits, and will sample non-fixing commits as a control group for Q1.4.

- **Scope:** the top 10 projects from Query 1, as the question refers to "those projects".
- **Version of the code:** for Q1.4, the CFG is taken before the fix, by calling `getsnapshot` at the parent revision. This is the version that contains the bug. The fixed version would bias the comparison, because the fix itself may deepen the CFG. For example, a null check adds a branch.
- **Indicator of a bug:** a method changed by a fixing commit is assumed to have been faulty.

Projects selected from the full version may be absent from the medium version. Their availability will be checked before the version for the final run is confirmed.

### 2.5 Analysis

Python scripts generate the tables, the figures and [`RESULTS.md`](RESULTS.md). Projects are ranked by number of fixing commits, which answers Q1, and by their share of all commits as a complement. The analysis for Q1.4 will control for method size, since larger methods tend to have deeper CFGs.

The size of the top 10 is set by the question. The following parameters are choices of this study:

| Parameter | Value | Justification |
| --- | --- | --- |
| Minimum number of commits in the ranking by share | 50 | Excludes very small projects, whose rates are unstable. The value is arbitrary and the ranking is sensitive to it: three of the ten projects remain with a minimum of 200 |
| Threshold of the toxicity classifier (Q1.3) | To be defined | To be justified with a manual review of the flagged messages |
| Sampling rate of the control group (Q1.4) | To be defined | To be justified by the number of fixing commits and the cost of the query |
| Definition of CFG depth (Q1.4) | To be defined | CFGs may contain cycles, so the treatment of loops must be specified |

### 2.6 Related work

- Soto et al. (2016) study bug-fixing commits in Java with Boa, and provide the reference counts used in this study.
- Campos and Maia (2018) study the same September 2015/GitHub dataset and identify fixes with `isfixingrevision`. They report 4,590,405 fixing commits.
- Pan et al. (2009) define 27 bug fix patterns based on the syntax of the changed code. They offer a structural view of fixes that complements the message-based types of Q2 and relates to the CFG analysis of Phase 2.

## 3. Results

### 3.1 Commit counts

| Measure | Value |
| --- | --- |
| Projects with at least one commit | 282,780 |
| Projects with at least one fixing commit | 101,507 (35.9%) |
| Total commits | 23,229,406 |
| Fixing commits | 4,590,679 (19.8%) |

The totals of commits and fixing commits are identical to those reported by Soto et al. (2016). The output was also checked for consistency: every line was parsed, no project is duplicated within a counter, and the categorized and uncategorized commits add up to the total of fixing commits.

### 3.2 Top projects

The top 10 projects and their characteristics are reported in [`RESULTS.md`](RESULTS.md). Repositories are ranked individually, so copies of the same software are not merged: four of the ten are GlusterFS repositories and two are Mylyn Tasks repositories.

### 3.3 Problem types

Only 13.0% of fixing commits name a type of problem covered by the taxonomy. Among them, the most common are uncaught exceptions (CWE-248), code quality and null pointer dereferences (CWE-476). The result ranks the problems named in commit messages, not the problems in all fixes. The full table is in [`RESULTS.md`](RESULTS.md).

## 4. Limitations and threats to validity

- **Sampling:** the CFG analysis is planned on the medium version and may not generalize to the full dataset. No result should be generalized to other languages.
- **Forks and mirrors:** copies of the same software share commits, which inflates the totals and fills the ranking with repeated projects. The top 10 contains six distinct pieces of software.
- **Identification of fixes:** `isfixingrevision` is an established method, but it relies on commit messages. Some fixes will be missed and some unrelated commits included. In seven of the top 10 projects, more than 80% of commits are classified as fixes, which may reflect message conventions.
- **Classification by type:** the types come from a keyword heuristic. They cover 13.0% of fixing commits, and some keywords are broad.
- **Noisy indicator of bugs (Q1.4):** not every method changed by a fixing commit was faulty, and methods with undiscovered bugs may be in the control group.
- **Small sample (Q1.4):** ten projects, several of them copies, are not enough to generalize a correlation.
- **Excluded projects:** removing projects that cause `getcfg` to fail may introduce selection bias.
- **Dataset age:** although the dataset was released in October 2019, its totals match those of the September 2015 dataset, and the top 10 projects have no commits after 2014. The results do not reflect later development.

## 5. Reproducibility

A Boa account is required and can be requested through [boalang.org](https://boalang.org).

To repeat Phase 0:

1. Sign in to Boa and open the query page.
2. Select one of the datasets listed in Section 2.1.
3. Submit the contents of `queries/validation/dataset_verification.boa`.
4. Compare the compilation and execution status with the table of results in Section 2.1.

This phase is repeated by hand because its jobs are expected to fail. The remaining queries are executed by a script.

### 5.1 Running the queries

Python 3.10 or later is recommended. From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # then fill in BOA_USER and BOA_PASSWORD
python scripts/run_jobs.py
```

The credentials can also be set directly as environment variables, which take precedence over `.env`. The `.env` file is ignored by git and must not be committed.

The script submits the jobs listed in [`jobs.yaml`](jobs.yaml) to Boa in order. Each job starts only after the previous one has ended, and its output is saved in `data/raw/`. The totals from Query 1 can be compared with Section 3.1.

The script connects to the API at `boalang.org`. The default address in `boa-api` 0.1.14, `boa.cs.iastate.edu`, was unreachable when the script was tested. Each download is checked against the output size reported by Boa.

Boa does not keep full outputs indefinitely: for some older jobs, only the first 64 KB remain available. Downloaded outputs should therefore be backed up.

To run specific jobs, pass their names from the manifest. Adding `--force` runs them again without affecting the others:

```bash
python scripts/run_jobs.py --only common_categories --force
```

Jobs selected with `--only` still run in manifest order, and disabled jobs are still skipped.

| Situation | Behavior |
| --- | --- |
| The output file already exists | The job is skipped with a warning. Use `--force` to run the enabled jobs again |
| A job fails to compile or execute | The error is logged and the script stops. Use `--keep-going` to continue with the next job |
| Contact with Boa is lost during a job | The script always stops, because the job may still be running on the cluster |
| The script is interrupted with Ctrl+C | The script asks Boa to stop the current job |

To generate the tables, the figures and `RESULTS.md` from both outputs:

```bash
python analysis/analyze_phase1.py \
  --input data/raw/01_common_categories.txt \
  --metadata data/raw/02_project_metadata.txt
```

The ranking by share includes only projects with at least 50 commits, which can be changed with `--min-commits`. The interpretations in `RESULTS.md` are written by hand and kept when the script runs again, so they must be reviewed if the input or the threshold changes.

To reproduce the baseline of the detection comparison, which is not part of the detection method, set `enabled: true` for `fix_detection_baseline` in `jobs.yaml` and run `python scripts/run_jobs.py --only fix_detection_baseline`. Its 100 projects with the most matching commits are listed in [`results/validation_fix_detection_baseline.csv`](results/validation_fix_detection_baseline.csv), next to the counts and ranks given by `isfixingrevision`.

### 5.2 Adding a query

Save the `.boa` file in `queries/` and add an entry to `jobs.yaml`:

```yaml
  - name: common_categories
    query: queries/common_categories.boa
    dataset: 2019 October/GitHub
    tier: full
    output: data/raw/01_common_categories.txt
    enabled: true
```

| Field | Meaning |
| --- | --- |
| `name` | Short unique identifier |
| `query` | Path to the query, inside `queries/` |
| `dataset` | Dataset name as shown on Boa, without the size suffix |
| `tier` | `small`, `medium` or `full` |
| `output` | Path of the output file, inside `data/raw/` |
| `enabled` | `false` keeps the job listed without running it |

### 5.3 Dependency between queries

The script submits each query exactly as written. The list of projects in `queries/project_metadata.boa` is the top 10 from Query 1, copied by hand. The analysis script stops with an error if the two lists differ.

Query 2 will depend on the output of Query 1: the URLs of the top-ranked projects must be inserted into its source before it is submitted. This preparation step is not implemented yet. Until it is, the Query 2 job should remain disabled in `jobs.yaml` while its project list is being prepared.

## 6. Repository structure

| Path | Contents |
| --- | --- |
| `jobs.yaml` | Ordered list of Boa jobs to run |
| `queries/` | Boa queries that produce the results |
| `queries/validation/` | Queries used only for validation: dataset selection and the baseline of the detection comparison |
| `scripts/` | Script that runs the Boa jobs |
| `data/raw/` | Outputs downloaded from Boa (not versioned because of their size) |
| `analysis/` | Python analysis scripts |
| `results/` | Result tables (CSV) |
| `figures/` | Figures |
| `RESULTS.md` | Results and their interpretation |
| `screenshots/` | Evidence from each phase |

## References

- E. C. Campos and M. A. Maia. Mining Historical Information to Study Bug Fixes. In *Information Technology - New Generations*, Springer, 2018. [doi:10.1007/978-3-319-54978-1_68](https://doi.org/10.1007/978-3-319-54978-1_68)
- K. Pan, S. Kim and E. J. Whitehead Jr. Toward an understanding of bug fix patterns. *Empirical Software Engineering*, 14(3):286-315, 2009. [doi:10.1007/s10664-008-9077-5](https://doi.org/10.1007/s10664-008-9077-5)
- M. Soto, F. Thung, C.-P. Wong, C. Le Goues and D. Lo. A deeper look into bug fixes: patterns, replacements, deletions, and additions. In *Proceedings of the 13th International Conference on Mining Software Repositories (MSR)*, pages 512-515, 2016. [doi:10.1145/2901739.2903495](https://doi.org/10.1145/2901739.2903495)
