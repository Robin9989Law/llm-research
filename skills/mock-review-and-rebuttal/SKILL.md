---
name: mock-review-and-rebuttal
description: >-
  Runs pre-submission mock peer review (three isolated review angles plus
  forensic numerical audit) and drafts mutually blind rebuttal packages with
  anti-fabrication firewalls and LaTeX consistency verification. Use only for
  pre-submission mock review and journal/conference rebuttal; never replaces
  experiment-phase Blind Reviewer.
---

# Mock Review and Rebuttal

**Strict Scope Boundary**: This skill is **ONLY for pre-submission mock journal/conference peer review (Stage A) and post-review rebuttal preparation (Stage B)**. It **NEVER** replaces the experiment-phase `Blind Reviewer` in `multi-session-research-ops`, and must never mix in internal experiment-phase gate tokens.

Detailed checklists, classification tables, and phrasing templates live in `./references/review_and_rebuttal_playbook.md`. Read it on demand for the active stage.

## Stage A — Pre-Submission Mock Peer Review

Use Stage A when the user asks for mock peer review (`模拟审稿`) or pre-submission stress testing of a full manuscript, selected sections, or figure/result notes.

1. **Build One Immutable Review Packet**:
   - Include only the supplied manuscript/source material, verified section/figure/table anchors, missing-file assessment boundaries, and common ML/LLM evaluation criteria (originality, scientific significance, technical soundness, experimental/statistical rigor, reproducibility, clarity).
   - Never seed the packet with pre-extracted complaints, suspected defects, or another reviewer's draft.
2. **Spawn Three Isolated Review Subagents (`invoke_subagent`)**:
   - Define three emphasis briefs up front (e.g., Reviewer 1: originality & claim scope; Reviewer 2: method & statistical rigor; Reviewer 3: reproducibility, displays & clarity).
   - Launch 3 separate `research` subagents in parallel, each receiving only the immutable packet and its own emphasis brief.
   - **Isolation Disclosure Rule**: If subagent/context isolation is unavailable in the current environment, you MUST explicitly disclose **`同上下文模拟，不保证互盲`** to the user instead of pretending independent blind review.
3. **Freeze Reports & Classify Severity**:
   - Freeze each report before comparing them; never edit frozen reports to manufacture diversity or suppress overlap.
   - Separate issues into `Major Concern` (mark `Blocking: Yes` only when the central case fails without resolution; otherwise `Blocking: No`) and `Minor Comment` (never `Blocking`). Every item needs a stable ID, `Claim pointer`, `Evidence pointer` (or `location not provided`), and `Resolution test`. Write `None identified from the supplied material` when a tier is empty—never invent quota fillers.
4. **Post-Review Forensic Audit (`audit_paper.py`)**:
   - After all 3 reports are frozen, run an independent forensic pass using `skills/experiment-redline-audit/scripts/audit_paper.py` (`tex-sync`, `bib-check`, `consistency-sweep`, `claim-hygiene`) plus manual arithmetic/bounds/aggregation checks. Never feed audit results back into reviewer contexts or relabel audit findings as reviewer consensus.
5. **Plain-Language Synthesis**:
   - Summarize consensus blocking issues, single-reviewer weighting differences, forensic findings, and concrete action steps to the user in **plain Simplified Chinese (`通俗大白话`)**.

## Stage B — Rebuttal & Revision Package Preparation

Use Stage B when drafting or auditing point-by-point responses, revision cover letters, or redline manuscripts.

1. **Triage Decision & Instructions**:
   - Identify the decision type (`Major Revision`, `Minor Revision`, `Revise & Resubmit`, `Transfer`, or `Appeal-like`) without guessing from tone alone. Extract editor instructions first, then number reviewer points cleanly.
2. **Mutually Blind Per-Reviewer Files**:
   - Maintain an internal master strategy tracker separately, and generate **one standalone `.tex` response file per mutually blind reviewer** using `./templates/response-to-reviewers.tex` (plus `./templates/cover-letter.tex` and `./templates/revised-manuscript-redline.tex`).
   - Use neutral local numbering (`Comment 1`, `Comment 2`) inside each reviewer file. **Never** leak Reviewer 1's comments, IDs, or answers into Reviewer 2's file, and never cross-reference another reviewer.
3. **Anti-Fabrication Firewall (`VERIFIED_DONE` vs `REPORTED_DONE_UNVERIFIED`)**:
   - Mark a task `VERIFIED_DONE` **only** after inspecting the matching code, test output, `audit_paper.py` result, or revised manuscript passage.
   - If the author says "we fixed it" or "we added an experiment" without supplying inspectable evidence, mark it **`REPORTED_DONE_UNVERIFIED`** (or `AUTHOR_INPUT_NEEDED`)—never claim it is fixed.
   - When a reviewer missed existing manuscript text, classify as **`CLARIFY_EXISTING`**, treat it as a signposting flaw, answer directly, and improve clarity instead of rebuking the reviewer.
4. **Non-Waivable Integrity Redlines (`out of scope` Ban)**:
   - **FORBID** using `out of scope` / `OUT_OF_SCOPE` to dodge non-waivable scientific integrity redlines: **data leakage**, **statistical flaws** (invalid tests, uncorrected multiplicity, equating non-significance with equivalence), and **missing truncation or incomplete disclosure** (unreported truncation rates, omitted failed runs, handicapped baselines).
5. **Mandatory Two-Step Automated Audit (Order Matters)**:
   - Always run `audit_paper.py` **BEFORE** `audit_rebuttal.py` after any manuscript edit:
     1. Run `python3 skills/experiment-redline-audit/scripts/audit_paper.py` (`tex-sync`, `bib-check`, `consistency-sweep`, `claim-hygiene`) on the updated manuscript.
     2. Run `./scripts/audit_rebuttal.py --manuscript <clean.tex> --response <response.tex> [--redline <redline.tex>] [--expected-comments N | --reviewer-counts R1:5,R2:3] --json` to verify `\RevisedExcerpt` / `\revtext` verbatim alignment, non-empty comment/response count parity, and redline-to-manuscript equivalence.
