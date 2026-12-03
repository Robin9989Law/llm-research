---
name: research-novelty-and-framing-audit
description: >-
  Audits research novelty, primary-text fidelity, logical coherence, and
  engineering ROI before committing to a thesis, paper proposal, or compute
  plan. Use when brainstorming or recommending research directions, switching
  tracks, starting a new ML/LLM research project, conducting literature novelty
  checks, positioning a new research direction, pivoting after literature
  collisions, reviewing plan.md / research proposals, or evaluating publication
  potential.
---

# Research Novelty & Framing Audit

Stress-test research framing before writing code or running GPUs. The goal is
to falsify weak novelty claims early, represent prior work with complete
fidelity, and eliminate forced stitching.

## Pre-Discussion Hard Gate — Search & Read Before Concluding

During **any** research-topic ideation, direction recommendation, or
track-switching discussion:

1. **Mandatory Search + Primary-Text Read First**: Before presenting ranked
   recommendations, gap claims ("X is still open"), or feasibility conclusions,
   execute **Step 1 (Adversarial Multi-Angle Literature Search)** and **Step 2
   (Primary-Text Deep Read of the 3–5 closest 12–24 month papers' Method,
   Experiments, Ablations, and Limitations)** for **each** candidate direction.
2. **Ban Memory-Only Pitches**: Never pitch, rank, or recommend "open /
   high-ceiling / promising" tracks from parametric memory or high-level search
   summaries alone.
3. **Unverified Seed Rule**: If search/fetch tools are unavailable, or if the
   user explicitly asks for raw brainstorming seeds *before* deep reading, label
   every candidate `[UNVERIFIED SEED — NOT YET AUDITED]`, state exact unverified
   boundaries, and **withhold** novelty, collision, priority, and feasibility
   conclusions until Step 1 and Step 2 complete.
4. **Kill-Early Discipline**: If primary-text inspection reveals a candidate is
   already saturated (`DROP / TOO CROWDED`), report the verified collision
   honestly instead of trying to salvage it by stacking qualifiers.

## Step 0 — Project Kickoff & Notion Notebook Setup (New Projects)

When starting a new ML/LLM research project (or before beginning an end-to-end
audit cycle without an active project notebook):

1. **Request a blank Notion notebook**: Ask the user for a blank Notion page
   URL or page ID to serve as the live research notebook. If the user prefers
   local-only documentation or Notion MCP tools are unavailable, fall back
   cleanly to local Markdown artifacts/files without blocking progress.
2. **Plan with dedicated databases**: Once a Notion page is provided, fetch it
   first, read `./references/notion_workspace_blueprint.md`, and structure the
   notebook using **separate databases per content type** rather than one flat
   text page:
   - Create `研究工作日志与成果库` and `邻近文献原文精读台账` at kickoff.
   - Create `实验与消融记录库` when the project progresses to Smoke / Pilot /
     Full compute runs.
3. **Log sequentially with timestamps**: Record every major milestone (kickoff,
   multi-angle search, paper deep-read, logic/framing audit, plan review,
   pivot/stop verdict) as a numbered row (`序号`) with a `YYYY-MM-DD HH:mm`
   timestamp in `RICH_TEXT` (never `DATE` properties with colon keys; follow all
   MCP serialization rules in `./references/notion_workspace_blueprint.md`).

## Step 1 — Adversarial Multi-Angle Literature Search (Break Keyword Blind Spots)

Search with the mindset of **trying to prove your idea already exists**, not
confirming it is novel:

1. Expand 3–4 cross-community synonym sets and negative-mechanism terms beyond
   your own phrasing (e.g., `early abort`, `doomed`, `unsolvable`, `capability
   boundary`, `prompt shift`, `brittle`, `invariant`, `self-evaluation`).
2. Query both structured scholarly indexes (e.g., OpenAlex) and recent
   preprints/proceedings (arXiv, ICLR, ACL, EMNLP, NeurIPS, ICML) across the
   latest 12–24 months, and trace **lineage continuity** (e.g., 2024 → 2025 →
   2026) to spot dead-end lines already superseded by native tool-use or newer
   paradigms (anchor primary claims on peer-reviewed venues; label preprints as
   secondary).
3. Never rely on a single keyword cluster or self-coined terminology to declare
   a gap open.

## Step 2 — Primary-Text Deep Read & Honest Reading Ledger (Zero Strawmanning)

Never judge or dismiss competing papers from titles, snippets, or search
summaries alone:

1. **Fetch primary texts**: For the 3–5 closest competing/SOTA papers, read the
   actual Method, Experiments, Ablations, and Limitations sections in full.
2. **Steel-man prior work**: Record each paper's exact setup, models, datasets,
   strongest baselines beaten, and key ablations before identifying any gap.
3. **Explicit Reading Ledger**: Maintain a transparent table separating what
   sections were directly read from what sections were not read; never assert
   that a prior paper "ignored X" or "blindly assumed Y" unless verified in its
   text.
4. **Context-Isolated Auditing & Secondary-Summary Verification**: When reading
   multiple papers with AI assistance, audit each paper in a clean, isolated
   context (to avoid sycophantic confirmation bias across long conversations),
   and verify any numbers, formulas, or attributions from meeting notes or
   secondary summaries against the primary PDF/transcript before citing.

## Step 3 — Six Framing & Logic Redline Checks (Kill Forced Stitching)

Inspect the proposal against six hard tests:

1. **Single-Tension Test**: Does the plan revolve around one coherent core
   question? Reject plans that stitch together weakly related pillars solely to
   satisfy a project label, dodge a collision by adding qualifiers, or reuse
   existing repo utilities.
2. **Invariance vs. Adaptation Ground-Truth Check**: Whenever claiming a model or
   router should remain "invariant" under prompt wrappers/perturbations, verify
   whether each wrapper preserves or alters the true optimal answer/policy
   (never conflate meaning-preserving surface noise with functional constraints
   or few-shot examples that genuinely change task difficulty).
3. **Feasibility, Free-Baseline & Construct Check**:
   - Identify every **zero-extra-cost baseline** from the same forward pass
     (e.g., paired logits, entropy, margins) and verify cross-family features are
     dimension-compatible and read at semantically valid token positions.
   - Calculate full-grid compute under the actual inference stack (continuous
     batching vs. padded batching, tail-length truncation) and check real-world
     engineering ROI rather than offline metric gaming.
4. **Falsifiable Micro-Pilot Gate**: For any unverified pain point, define a
   small, fast falsification pilot (e.g., 200–400 items, a few GPU-hours) with
   a pre-registered decision tree and stop-loss condition; verify all gate
   metrics via 0-compute extreme-positive and paired-null simulations first.
5. **Construct Definition, Abstraction Isolation & Attribution Check**:
   - Replace vague adjectives ("strong/weak", "hard/easy") and deployment-location
     proxies ("local vs. cloud API") with measurable interface/capability terms.
   - Separate **cost reduction**, **same-capability accuracy gain**, and **0→1
     compositional functionality**; verify at the exact abstraction layer and
     confirm gains are not misattributed to deterministic external parsers/tools
     solving the task for the models.
   - Derive theoretical preconditions and failure boundaries **Top-Down** before
     generalizing from Bottom-Up empirical sweeps (guard against sample
     coincidence), and ban decorative formalism (e.g., invoking category theory
     or Turing completeness without real proofs).
6. **Negative-Boundary Lock & Experiment Freeze (Mid/Late-Stage Discipline)**:
   When de-leaked evaluations and fair equal-compute baselines repeatedly expose
   strong negative boundaries across core regimes, prioritize **freezing
   experimental scope** and pivoting the thesis framing from *universal SOTA
   superiority* to *scoped operational boundaries and failure anatomy* rather than
   spawning endless patch experiments to rescue an overclaimed narrative.

## Step 4 — Sober Go / Pivot / Drop Deliverable

Use the structured templates in `./references/audit_templates.md` (Multi-Angle
Search Log, Primary-Text Reading Ledger, and Ten-Point Framing Checklist) and
report concisely without hype or inflated venue promises:

1. **Collision Matrix & Primary-Text Reading Ledger** (exact papers, venues,
   verified claims, and unread boundaries).
2. **Logic & Feasibility Fractures** (any stitched pillars, invariance errors,
   dimension mismatches, or compute bottlenecks).
3. **Conditioned Venue Assessment** (explicitly distinguish upside vs. baseline
   vs. null outcomes; never promise top-tier acceptance before pilot data).
4. **Explicit Verdict**: `PROCEED TO MICRO-PILOT`, `NARROW & REFRAME`, `PIVOT DOMAIN`, or `DROP`, with the smallest falsifying next step (or verified kill rationale).
5. **Notion Sync (if configured)**: Sync verified paper entries into
   `邻近文献原文精读台账` and append the numbered, timestamped
   (`YYYY-MM-DD HH:mm`) audit milestone to `研究工作日志与成果库`.
