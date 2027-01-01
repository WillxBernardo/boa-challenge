# Boa Challenge: CFGs of Bug-Fixing Commits

Mining software repositories with [Boa](https://boalang.org) to study commits that fix bugs, vulnerabilities and issues in Java projects.

The project has three goals:

1. Build a dataset of control-flow graphs (CFGs) from fixing commits. Each row holds `project_url`, `commit_url`, `commit_message` and the serialized CFG (nodes and edges as strings).
2. Use the data to answer these questions:
   - Which 10 projects have the most fixing commits?
   - What characteristics do they share?
   - Is there incivility in the commit messages?
   - Is CFG depth related to the presence of bugs?
   - Which types of problem are most common?
3. Present the methodology, findings and limitations in a slide deck.

## Status

- [x] Phase 0: dataset validation and selection
- [ ] Query 1: fixing commits per project and message categories
- [ ] Query 2: CFG extraction for the top projects
- [ ] Analysis and figures
- [ ] Slide deck

## Repository layout

| Path | Contents |
| --- | --- |
| `queries/` | Boa queries (`.boa`) |
| `data/raw/` | Outputs downloaded from Boa (not versioned) |
| `analysis/` | Python analysis scripts |
| `screenshots/` | Screenshots of each step |

## Phase 0: dataset validation

Every candidate dataset went through the same two checks: compile a query that calls `getcfg`, and read the dataset's statistics page on Boa.

| Dataset | Result | Decision |
| --- | --- | --- |
| 2019 October/GitHub | Valid; Java, with small, medium and full versions | **Selected** |
| 2022 January/Java | Valid; full version only | Not selected: no smaller version for debugging |
| 2021 Aug/Kotlin | Valid | Not selected: not Java, the conventional language for this kind of study |
| 2013 September/SF | Failed: `no such function getcfg` | Rejected: no CFG support |

The validation query is [`queries/dataset_verification.boa`](queries/dataset_verification.boa). It counts revisions, revisions whose message matches a fix-related keyword, methods, and CFG nodes.

### Why 2019 October/GitHub

The deciding factor was feasibility. Jobs over the full datasets exceed the cluster's time limit, so queries are debugged on the **small** version and final results will come from the **medium** version. Results therefore describe a sample of the dataset, not all of it.

### Boa limitations found so far

| Problem | Handling |
| --- | --- |
| `getcfg` throws `IndexOutOfBounds` on methods without a body | Guard with `if (len(m.statements) > 0)` |
| `getcfg` throws `NullPointerException` on some method bodies in specific projects. Boa has no try/catch, so one such project fails the whole job | Identify those projects and exclude them by id |
| A null commit log throws `NullPointerException` | Guard with `if (def(rev.log))` |
| Full datasets exceed the cluster's time limit | Debug on small, run the final queries on medium |

## Planned approach

1. **Query 1 (all projects):** count total and fixing commits per project and categorize the messages. This feeds the project ranking and the analysis of problem types.
2. **Query 2 (top projects from Query 1):** serialize the CFG of each method in the Java files modified by fixing commits, and sample non-fixing commits as a control group.
3. **Python analysis:** build the final CSV, answer the questions and generate the figures.

Fixing commits are identified by keywords in the commit message. This is a heuristic, so its precision will be estimated on a manually labeled sample.

## Reproducing

Running the queries requires a Boa account, which can be requested through [boalang.org](https://boalang.org).

To repeat the Phase 0 validation:

1. Sign in to Boa and open the query page.
2. Select a dataset from the table above.
3. Paste the contents of `queries/dataset_verification.boa` and submit it.
4. Check whether the query compiles, then read the dataset's statistics page.

For debugging runs, use the small version of 2019 October/GitHub. Save downloaded outputs in `data/raw/`.
