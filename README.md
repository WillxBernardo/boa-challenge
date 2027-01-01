# Control-Flow Graphs of Bug-Fixing Commits: A Repository Mining Study with Boa

This repository documents a study of commits that fix bugs, vulnerabilities and issues in open-source Java projects. The data is mined with [Boa](https://boalang.org), a language and infrastructure for analyzing software repositories at scale. This document records the methodology, the decisions behind it, the evidence collected and the known limitations. It is updated as each phase is completed.

**Current status:** Phase 0 (dataset selection) is complete. Data extraction has not started.

| Phase | Description | Status |
| --- | --- | --- |
| 0 | Dataset validation and selection | Complete |
| 1 | Fixing commits per project and message categories (Query 1) | Pending |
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

**2019 October/GitHub** was selected because it is the only candidate shown to meet all three criteria. Queries will be debugged on its small version, and the final results will be obtained from the medium version. The findings will therefore describe a sample, not the full dataset.

Compilation shows that `getcfg` is available, but no validation job ran to completion, so Phase 0 produced no counts. The runtime errors are addressed in Section 2.2.

### 2.2 Platform constraints

The following constraints were identified during validation and apply to all subsequent queries:

| Constraint | Mitigation |
| --- | --- |
| `getcfg` throws an `IndexOutOfBounds` exception on methods without a body | Guard with `if (len(m.statements) > 0)` |
| `getcfg` throws a `NullPointerException` on some method bodies in specific projects. Boa has no exception handling, so a single failure ends the job | Identify the affected projects and exclude them by id |
| A null commit log causes a `NullPointerException` | Guard with `if (def(rev.log))` |
| Queries over full datasets exceed the cluster's time limit | Debug on the small version; run final queries on the medium version |

The validation query already guards against null logs and empty methods. The `NullPointerException` in jobs 113467 and 113469 is therefore attributed to `getcfg`. Boa reported the failing input keys as `1287859` and `148195302`, respectively. Every excluded project will be reported.

### 2.3 Identification of fixing commits (planned)

Fixing commits will be identified by matching keywords against the lowercase commit message. The keyword list in the validation query is **preliminary** and served only to test the datasets. The final expression will be defined before Phase 1 and tested on the small version.

Plain substring matching is prone to false positives: `bug` matches "debug", `fix` matches "prefix" and `patch` matches "dispatch". The final expression will be designed to reduce such matches, and its precision will be estimated on a manually labeled sample.

### 2.4 Data extraction (planned)

Extraction is divided into two queries, so that the costly CFG computation is limited to selected projects:

1. **Query 1, all projects:** counts total and fixing commits per project and categorizes the messages. It supports the project ranking (RQ1) and the analysis of problem types (RQ5).
2. **Query 2, top-ranked projects from Query 1:** serializes the CFG of each method in the Java files modified by fixing commits. It also samples non-fixing commits as a control group for RQ4.

### 2.5 Analysis (planned)

Python scripts will assemble the final dataset, answer the research questions and generate the figures. Projects will be ranked both by number of fixing commits and by their share of all commits, with a minimum number of commits per project. The analysis for RQ4 will control for method size, since larger methods tend to have deeper CFGs.

## 3. Results

No results are available yet. This section will be completed after Phases 1 to 3.

## 4. Limitations and threats to validity

- **Sampling:** results will come from the medium version of the dataset and may not generalize to the full dataset or to other languages.
- **Commit classification:** commit messages are an imperfect indicator of fixes. Some fixes will be missed and some unrelated commits included.
- **Excluded projects:** removing projects that cause `getcfg` to fail may introduce selection bias.
- **Dataset age:** the selected dataset dates from October 2019 and does not reflect later development.

## 5. Reproducibility

A Boa account is required and can be requested through [boalang.org](https://boalang.org). To repeat Phase 0:

1. Sign in to Boa and open the query page.
2. Select one of the datasets listed in Section 2.1.
3. Submit the contents of `queries/dataset_verification.boa`.
4. Compare the compilation and execution status with the table of results in Section 2.1.

## 6. Repository structure

| Path | Contents |
| --- | --- |
| `queries/` | Boa queries |
| `data/raw/` | Outputs downloaded from Boa (not versioned because of their size) |
| `analysis/` | Python analysis scripts |
| `screenshots/` | Evidence from each phase |
