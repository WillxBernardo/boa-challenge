# Control-Flow Graphs of Bug-Fixing Commits: A Repository Mining Study with Boa

This repository documents a study of commits that fix bugs, vulnerabilities and issues in open-source Java projects. The data is mined with [Boa](https://boalang.org), a language and infrastructure for analyzing software repositories at scale. This document records the methodology, the decisions behind it, the evidence collected and the known limitations. It is updated as each phase is completed.

**Current status:** Phase 0 (dataset selection) and Part A of Phase 1 (commit counts per project) are complete.

| Phase | Description | Status |
| --- | --- | --- |
| 0 | Dataset validation and selection | Complete |
| 1A | Total and fixing commits per project (Query 1, ranking) | Complete |
| 1B | Message categories (Query 1, taxonomy) | Pending |
| 2 | CFG extraction for the selected projects (Query 2) | Pending |
| 3 | Statistical analysis and figures | Pending |
| 4 | Slide deck | Pending |

## 1. Objectives

The study has two objectives:

1. Build a dataset of control-flow graphs (CFGs) from fixing commits, in which each row contains `project_url`, `commit_url`, `commit_message` and the serialized CFG (nodes and edges as strings).
2. Use the mined data to answer the following research questions:

| ID | Research question |
| --- | --- |
| RQ1 | Which 10 projects have the most fixing commits? |
| RQ2 | What characteristics do these projects share? |
| RQ3 | Is there incivility in the commit messages? |
| RQ4 | Is CFG depth related to the presence of bugs? |
| RQ5 | Which types of problem are most common? |

## 2. Methodology

### 2.1 Dataset selection (Phase 0)

#### Criteria

Candidate datasets were assessed against three criteria:

- **CFG support:** the dataset must accept queries that call `getcfg`, since the CFG is the central artifact of the study.
- **Language:** Java is preferred, as the conventional language for this kind of study.
- **Feasibility:** smaller versions of the dataset should be available, so that queries can be debugged and completed within the cluster's time limit.

#### Procedure

The same query, [`queries/dataset_verification.boa`](queries/dataset_verification.boa), was submitted to each candidate, and each dataset's statistics page on Boa was consulted. The query counts revisions, revisions whose message matches a fix-related keyword, methods and CFG nodes. Its main purpose was to establish whether `getcfg` is available, which is determined at compilation.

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
| Commit-level queries: ranking (RQ1) and taxonomy (RQ5) | Full | The ranking query completed on the full version in 39 seconds (Section 2.3) |
| CFG queries that call `getcfg` (RQ4 and the CFG dataset) | Small for debugging, medium planned for the final run | They traverse the source code, which is far more expensive |

This revises the initial plan, which used the medium version for all final results. The ranking now covers the full dataset rather than a sample.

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

### 2.3 Project ranking and identification of fixing commits (Phase 1, Part A)

The ranking query, [`queries/ranking_projects.boa`](queries/ranking_projects.boa), counts the total commits and the fixing commits of each project.

**Identification of fixing commits.** A commit is classified as a fix when its lowercase message matches:

```text
\b(bug|fix|patch|issue|error|vulnerab|cve-|npe|overflow|security|buffer|inject|lint)
```

The guard `def(node.log)` skips commits without a message. The word boundary (`\b`) requires the keyword to start a word, which excludes matches such as "debug", "prefix" and "dispatch" that the simpler Phase 0 expression accepted. There is no boundary at the end, so variants such as "fixed" and "errors" are captured, but so are unrelated words such as "fixture". Precision will be estimated on a manually labeled sample.

**Optimization.** The `Revision` handler ends with `stop`, which prevents the visitor from descending into the changed files and their syntax trees. Only commit metadata is read.

**Execution.** Job 113474 ran on the full version of 2019 October/GitHub and finished in 39 seconds ([screenshot](screenshots/ranking/01_ranking_full.png)). The output is saved as `data/raw/01_ranking_full.txt`, which is not versioned because of its size (24 MB). It has one line per project and counter: `count_revisions` for all commits and `count_fix` for fixing commits. Projects without fixing commits have no `count_fix` line.

### 2.4 Data extraction (in progress)

Extraction is divided into two queries, so that the costly CFG computation is limited to selected projects:

1. **Query 1, all projects, full version:** the ranking part (Section 2.3) is complete and supports RQ1. The taxonomy part, still to be written, will categorize the messages for RQ5.
2. **Query 2, top-ranked projects from Query 1:** serializes the CFG of each method in the Java files modified by fixing commits. It also samples non-fixing commits as a control group for RQ4.

Projects selected from the full version may be absent from the medium version. Their availability will be checked before the version for the final run of Query 2 is confirmed.

### 2.5 Analysis (planned)

Python scripts will assemble the final dataset, answer the research questions and generate the figures. Projects will be ranked both by number of fixing commits and by their share of all commits, with a minimum number of commits per project. The analysis for RQ4 will control for method size, since larger methods tend to have deeper CFGs.

## 3. Results

### 3.1 Commit counts (Phase 1, Part A)

| Measure | Value |
| --- | --- |
| Projects with at least one commit | 282,780 |
| Projects with at least one fixing commit | 106,190 (37.6%) |
| Total commits | 23,229,406 |
| Commits classified as fixes | 5,024,703 (21.6%) |

The output was checked for consistency: every line was parsed, no project is duplicated within a counter, and no project has more fixing commits than total commits.

The top 10 is not reported yet because the raw ranking appears to contain several copies of the same software. For example, four of its first ten entries are GlusterFS repositories and two are Mylyn Tasks repositories, with similar counts. Forks and mirrors need to be handled before RQ1 is answered.

## 4. Limitations and threats to validity

- **Sampling:** the CFG analysis is planned on the medium version and may not generalize to the full dataset. No result should be generalized to other languages.
- **Forks and mirrors:** copies of the same software share commits, which inflates the totals and can fill the ranking with repeated projects.
- **Commit classification:** commit messages are an imperfect indicator of fixes. Some fixes will be missed and some unrelated commits included. Project conventions may also matter: in some of the highest-ranked projects, more than 80% of commits match, which may reflect standard message formats rather than actual fixes.
- **Excluded projects:** removing projects that cause `getcfg` to fail may introduce selection bias.
- **Dataset age:** the selected dataset dates from October 2019 and does not reflect later development.

## 5. Reproducibility

A Boa account is required and can be requested through [boalang.org](https://boalang.org).

To repeat Phase 0:

1. Sign in to Boa and open the query page.
2. Select one of the datasets listed in Section 2.1.
3. Submit the contents of `queries/dataset_verification.boa`.
4. Compare the compilation and execution status with the table of results in Section 2.1.

To repeat Phase 1, Part A:

1. Select the full version, listed as `2019 October/GitHub`.
2. Submit the contents of `queries/ranking_projects.boa`.
3. Save the output as `data/raw/01_ranking_full.txt` and compare its totals with Section 3.1.

## 6. Repository structure

| Path | Contents |
| --- | --- |
| `queries/` | Boa queries |
| `data/raw/` | Outputs downloaded from Boa (not versioned because of their size) |
| `analysis/` | Python analysis scripts |
| `screenshots/` | Evidence from each phase |
