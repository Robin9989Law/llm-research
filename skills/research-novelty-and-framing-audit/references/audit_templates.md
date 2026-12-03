# Research Novelty & Framing Audit Templates

Copy and fill out all three templates before writing code or running GPUs.

---

## Template 1 — Multi-Angle Adversarial Search Log

- **Proposed Direction**: `<1-sentence core claim>`
- **Search Date**: `<YYYY-MM-DD>`
- **Goal**: Actively try to **falsify** novelty by finding prior work using different terminology.

| Angle | Community / Framing | Query Terms & Negative-Mechanism Keywords | Sources Queried | Closest Hits Found |
|---|---|---|---|---|
| 1 | Direct phrasing | `<your terms>` | OpenAlex / arXiv | `<paper 1, ...>` |
| 2 | Failure / early-abort / boundary | `abort`, `doomed`, `unsolvable`, `capability boundary`, `early exit` | OpenAlex / ACL / EMNLP | `<paper 2, ...>` |
| 3 | Robustness / perturbation / invariance | `prompt shift`, `brittle`, `invariant`, `perturbation`, `placebo` | arXiv / ICLR / NeurIPS | `<paper 3, ...>` |
| 4 | Representation / probing / routing | `hidden state probe`, `prefill`, `latent routing`, `self-evaluation` | OpenAlex / ICML | `<paper 4, ...>` |

---

## Template 2 — Primary-Text Reading Ledger

Do **not** assert that a prior paper "ignored X" or "blindly assumed Y" unless verified in its primary text.

| Paper (Venue / arXiv ID) | Publication Status & Lineage (2024–2026) | Sections Directly Read | Unread Boundaries | Models, Datasets & Strongest Baselines Beaten | Author-Stated Limitations | Verified Open Boundary (No Guessing) |
|---|---|---|---|---|---|---|
| `<Author Year, Title, Venue/ID>` | `<Peer-reviewed / Preprint; active or superseded>` | `<e.g., Abstract, §1–§6, Tables 1–7>` | `<e.g., Appendix B–D>` | `<models, datasets, SOTA baselines>` | `<exact limitations from paper>` | `<only gaps confirmed in text>` |
| `<Paper 2>` | | | | | | |
| `<Paper 3>` | | | | | | |

---

## Template 3 — Ten-Point Framing & Logic Redline Checklist

- [ ] **1. Pre-Conclusion Literature Gate (Ideation / Recommendation)**: Every recommended direction, track comparison, or gap claim was preceded by adversarial cross-community search (Template 1) and primary-text inspection of the 3–5 closest 12–24 month papers (Template 2); no unverified seed is presented as a ranked recommendation or conclusion.
- [ ] **2. Single-Tension Test**: The proposal revolves around one coherent core question; no secondary pillar is stitched in merely to satisfy a project label, dodge a collision with extra qualifiers, or reuse old repo code.
- [ ] **3. Invariance vs. Adaptation Ground-Truth Check**: Every perturbation/wrapper claimed to require "invariance" has been checked to preserve the true optimal answer/policy (never conflating surface noise with functional constraints or few-shot examples).
- [ ] **4. Zero-Extra-Cost Baselines**: Every white-box probe/router explicitly benchmarks against free signals from the same forward pass (paired logits, entropy, top-2 margin) and external text baselines on identical splits.
- [ ] **5. Tensor Dim & Readout Position**: Cross-family features are dimension-compatible (no raw `h_s - h_b` across incompatible hidden sizes) and readouts occur at semantically valid token positions.
- [ ] **6. Actual Inference-Stack GPU-h Budget**: Total tokens, tail truncation length, and batching engine (continuous batching + prefix cache vs. padded HF) are calculated and feasible.
- [ ] **7. Real Engineering ROI**: Reported efficiency gains reflect real deployment trade-offs (wall-clock latency, white-box access assumptions, fallback behavior on failures) rather than offline-only metric gaming.
- [ ] **8. Micro-Pilot Gate + 0-Compute Dual Stress Test**: Pre-registered pilot stop-loss thresholds exist, and gate/metric formulas passed algebraic expansion + extreme-positive + paired-null Monte Carlo checks.
- [ ] **9. Conditioned Honest Venue Band**: Target venues are stratified by outcome scenarios (upside / baseline / null) with zero pre-pilot promises of top-tier acceptance.
- [ ] **10. Construct, Abstraction & Attribution Hygiene**: Terms are measurable and interface-scoped (no vague "strong/weak" or "local vs. cloud"); abstraction levels stay isolated; cost vs. accuracy vs. 0→1 functionality and tool attribution are separated; Top-Down boundaries precede Bottom-Up generalization without decorative formalism.
