# CRISP — Coding Research Infrastructure for Scientific Python

Skills and agent definitions for developing scientific software.

> **Personal use only.** This repository contains my personal agentic coding configuration — rules/instructions, specialist agents, skills, and templates tuned for scientific Python workflows across coding agents (GitHub Copilot and Antigravity).

Modular, single-source-of-truth customizations for scientific Python following the open Agent Skills (`SKILL.md`) and plugin (`plugin.json`) conventions.

## Quick Start

```bash
./scripts/install.sh --target all --link --hook   # install/link for Copilot + Antigravity and auto-sync on git pull
./scripts/install.sh --target agy --link          # sync Antigravity plugin (~/.gemini/config/plugins/crisp)
./scripts/install.sh --target copilot --link      # link Copilot customizations (~/.copilot)
./scripts/install.sh --check                      # validate frontmatter, skill names, rule sizes, and tool mappings
./scripts/install.sh --dry-run                    # preview without writing
./scripts/install.sh --uninstall --target all     # remove installed customizations
```

When `--hook` is used, a `.git/hooks/post-merge` hook automatically re-syncs the Antigravity plugin on every `git pull`, keeping both systems in lockstep without duplicating prose in Git.

## Workflow

```
New project idea
     │
     ▼
Project Planner agent           ← greenfield only: brainstorm, research, ProjectPlan.md, repo init
     │
     ▼
Planner agent                   ← clarify, grill-me if needed, decompose, write TODO.md
     │
     ▼  [Planning Gate: user says "go"]
     │
Builder agent                   ← completes related feature tickets with TDD
     │
     ▼  [Review Gate: Scientific Reviewer reviews the complete feature]
     │
Done (TODO.md feature marked ✅ finished)
```

For Snakemake features, the Planner can consult Snakemake Expert when workflow behavior or version-specific design affects scope or acceptance criteria. The Builder can consult it when implementation details are unclear. In these delegated consultations, the Expert provides guidance and official-source evidence; the Planner or Builder remains responsible for the plan, implementation, and validation. Snakemake Expert is also available for direct user requests.

### Work Modes

- **Discovery** — explore, prototype, tune. Skip planning ceremony. Open one TODO.md entry, then go to Builder.
- **Delivery** — production change with both gates enforced when using the CRISP custom agents.

In normal agent mode, apply planning, tests, and validation proportionately to the task. Formal TDD and the CRISP ticket/review workflow are used when explicitly requested or when the change warrants that rigor; they are not mandatory for trivial, low-risk edits.

## Instructions / Rules

Always-on context, scoped by file type (installed to `instructions/*.instructions.md` for Copilot and generated as `rules/*.md` for Antigravity):

| File | Applies to | Covers |
|---|---|---|
| `general.instructions.md` | all files | Workflow, change discipline, command discovery, security defaults |
| `python.instructions.md` | `*.py` | Imports, module layout, type hints, dead code rules |
| `tests.instructions.md` | `tests/**/*.py` | TDD cycle, test structure, maintainability (DRY setup / DAMP tests, fixtures, parametrization), mocking, anti-patterns |
| `scientific.instructions.md` | `*.py`, `*.ipynb` | Units, shapes, dtypes, tolerances, validation independence, reproducibility |
| `snakemake.instructions.md` | `Snakefile`, `snakefile`, `*.smk` | Version-aware workflow authoring, configuration, resources, reproducibility, and validation |

Snakemake support in this profile is packaged as a user-invocable specialist agent plus a scoped workflow instruction.

## Agents

| Agent | Role |
|---|---|
| **Snakemake Expert** | User-invocable Snakemake workflow specialist for design, implementation, troubleshooting, and version-aware validation. Provides focused, advisory guidance when consulted by Planner or Builder. |
| **Planner** | The public workflow entry point. Clarifies requests, consults Snakemake Expert when workflow details affect scope, decomposes one feature into related tickets under a unique `Feature: <name>` section, writes TODO.md, enforces the planning gate, and hands the feature to Builder on "go". Does not implement. |
| **Project Planner** | Entry point for greenfield projects only. Three fixed stages: user discussion → implementation plan (`project-planning/ProjectPlan.md`, researched via the Researcher) → repository initialization (cleanup of spike code, git init, structure scaffold, instructions, license, packaging). Never implements project code; the only exception is throwaway spike code in `spikes/`. Hands back to the user — the Planner digests plan features into tickets. |
| **Builder** | Invoked by Planner. Completes every related feature ticket using an enforced TDD cycle, consults Snakemake Expert for unclear workflow details, discovers test/build commands, marks the feature 🔍 review, and hands the complete feature to Scientific Reviewer. |
| **Scientific Reviewer** | Invoked by Builder. Reviews the complete feature across six axes and, on APPROVE, restrictively marks the uniquely matched feature ✅ finished in `TODO.md`. |
| **Auditor** | Read-only cross-feature, subsystem, and repository audit. Uses Graphify for structural coverage and relevant specialist skills to report only evidence-backed, independently actionable findings for a normal agent to remediate. |
| **Researcher** | Literature research (with `web` tool) and bioinformatics pre-implementation review. |

## Skills

| Skill | Use when |
|---|---|
| `grill-me` | Task is underspecified — ask targeted questions before planning |
| `delivery-planning` | Decompose a feature into tickets, manage TODO.md lifecycle |
| `project-planning` | Write a researched implementation plan for a NEW project (Project Planner, Stage 2) |
| `scientific-testing` | Write tests with TDD and independent scientific validation |
| `scientific-validation` | Validate numerical computations against independent references |
| `software-quality-audit` | 6-axis code review before merge |
| `architecture-audit` | Review module boundaries, complexity, and coupling |
| `security-review` | Static security checklist (read-only) |
| `reproducibility-audit` | Audit stochastic reproducibility, seeds, provenance |
| `diagnose` | Debug with reproduce → minimize → hypothesize → fix loop |
| `profiling` | Measure performance, identify hot paths, optimise, re-measure |
| `release-summary` | Summarize conceptual changes since the last Git tag |
| `design-skill` | High-agency frontend UI/UX craft for research webapps and dashboards |
| `graphify` | Cross-module architecture analysis (manual only, forked context) |

## Templates

- **`SCIENTIFIC_CONTRACT.md`** — pre-implementation contract for numerical work: equations, units, shapes, tolerances, validation sources, stochastic policy, data provenance.
- **`TODO.md`** — planning file: one section per feature, tagged 🟡 active / 🔍 review / ✅ finished.
- **`PROJECT_PLAN.md`** — greenfield implementation plan skeleton (similar repos, technologies, MVP, features with dependencies and acceptance criteria, open risks). Used by the Project Planner at `project-planning/ProjectPlan.md`.
