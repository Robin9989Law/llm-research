#!/usr/bin/env python3
"""Zero-dependency dataset redline auditor for JSONL splits and parallel corpora.

Checks:
  1. Single-file integrity (--input): malformed JSON, duplicate IDs, normalized
     text duplicates, label balance, and sparse-stratum warnings.
  2. Cross-split leakage (--splits): ID overlap and normalized text overlap
     across any pair of split files.
  3. Parallel corpus alignment (--parallel SRC TGT): missing/duplicate ID
     suffixes, missing pairs, and answer label mismatches after stripping the
     leading "<dataset>/" ID prefix.

Exits with code 1 if any redline violation is found (malformed JSON, missing/null/duplicate
IDs, cross-split overlap, missing parallel pairs, or parallel label mismatches).
Sparse strata emit warnings without hard-failing.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path


def _norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def _id_suffix(item_id: str) -> str:
    return item_id.split("/", 1)[1] if "/" in item_id else item_id


def _extract_id(row: dict, id_field: str) -> str | None:
    """Return non-empty string ID or None when missing, null, or blank."""
    val = row.get(id_field)
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None


def _load_jsonl(path: Path) -> tuple[list[dict], list[tuple[int, str]]]:
    rows: list[dict] = []
    errors: list[tuple[int, str]] = []
    with path.open(encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            raw = line.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
                if not isinstance(obj, dict):
                    errors.append((lineno, "JSON line is not an object"))
                else:
                    rows.append(obj)
            except json.JSONDecodeError as exc:
                errors.append((lineno, f"JSONDecodeError: {exc.msg}"))
    return rows, errors


def audit_single(
    path: Path,
    *,
    id_field: str,
    text_field: str,
    label_field: str,
    stratum_field: str | None,
    min_stratum_frac: float,
) -> dict:
    rows, errors = _load_jsonl(path)
    ids = [uid for r in rows if (uid := _extract_id(r, id_field)) is not None]
    missing_id = len(rows) - len(ids)
    id_counts = Counter(ids)
    dup_ids = {k: v for k, v in id_counts.items() if v > 1}

    texts = [_norm_text(str(r[text_field])) for r in rows if text_field in r and r[text_field] is not None]
    dup_texts = sum(v - 1 for v in Counter(texts).values() if v > 1)

    labels = Counter(str(r[label_field]) for r in rows if label_field in r and r[label_field] is not None)
    max_label_dev = 0.0
    if labels:
        uniform = sum(labels.values()) / len(labels)
        max_label_dev = max(abs(c - uniform) / sum(labels.values()) for c in labels.values())

    warnings: list[str] = []
    if dup_texts > 0:
        warnings.append(f"{dup_texts} normalized duplicate `{text_field}` values within {path.name}")
    strata: dict[str, int] = {}
    if stratum_field:
        st_counts = Counter(str(r[stratum_field]) for r in rows if stratum_field in r and r[stratum_field] is not None)
        strata = dict(st_counts)
        if st_counts and rows:
            for k, c in sorted(st_counts.items()):
                frac = c / len(rows)
                if frac < min_stratum_frac:
                    warnings.append(
                        f"sparse stratum `{stratum_field}={k}`: {c}/{len(rows)} ({frac:.1%} < {min_stratum_frac:.1%})"
                    )

    hard_fail = bool(errors or missing_id or dup_ids)
    return {
        "file": str(path),
        "n_rows": len(rows),
        "n_unique_ids": len(id_counts),
        "n_duplicate_id_rows": len(ids) - len(id_counts),
        "duplicate_ids_sample": sorted(dup_ids)[:10],
        "missing_id_rows": missing_id,
        "malformed_json_lines": errors[:10],
        "duplicate_text_rows": dup_texts,
        "label_distribution": dict(labels),
        "max_label_dev_from_uniform": round(max_label_dev, 4),
        "strata": strata,
        "warnings": warnings,
        "passed": not hard_fail,
    }


def audit_splits(paths: list[Path], *, id_field: str, text_field: str) -> dict:
    loaded: list[tuple[Path, set[str], set[str], list[tuple[int, str]]]] = []
    malformed: dict[str, list[tuple[int, str]]] = {}
    for p in paths:
        rows, errs = _load_jsonl(p)
        if errs:
            malformed[str(p)] = errs[:10]
        ids = {uid for r in rows if (uid := _extract_id(r, id_field)) is not None}
        texts = {_norm_text(str(r[text_field])) for r in rows if text_field in r and r[text_field] is not None}
        loaded.append((p, ids, texts, errs))

    overlaps = []
    for i in range(len(loaded)):
        for j in range(i + 1, len(loaded)):
            p1, ids1, txt1, _ = loaded[i]
            p2, ids2, txt2, _ = loaded[j]
            id_ov = sorted(ids1 & ids2)
            txt_ov = sorted(txt1 & txt2)
            if id_ov or txt_ov:
                overlaps.append({
                    "pair": [p1.name, p2.name],
                    "n_id_overlap": len(id_ov),
                    "id_overlap_sample": id_ov[:10],
                    "n_text_overlap": len(txt_ov),
                })

    return {
        "splits": [str(p) for p in paths],
        "malformed": malformed,
        "overlaps": overlaps,
        "passed": not malformed and not overlaps,
    }


def _index_parallel_rows(
    rows: list[dict],
    *,
    id_field: str,
) -> tuple[dict[str, dict], int, list[str]]:
    """Index rows by ID suffix while tracking missing IDs and duplicate suffixes."""
    indexed: dict[str, dict] = {}
    missing_ids = 0
    duplicates: list[str] = []
    for row in rows:
        uid = _extract_id(row, id_field)
        if uid is None:
            missing_ids += 1
            continue
        suffix = _id_suffix(uid)
        if suffix in indexed:
            duplicates.append(suffix)
        else:
            indexed[suffix] = row
    return indexed, missing_ids, sorted(set(duplicates))


def audit_parallel(
    src_path: Path,
    tgt_path: Path,
    *,
    id_field: str,
    label_field: str,
) -> dict:
    src_rows, src_errs = _load_jsonl(src_path)
    tgt_rows, tgt_errs = _load_jsonl(tgt_path)

    src_map, src_missing, src_dups = _index_parallel_rows(src_rows, id_field=id_field)
    tgt_map, tgt_missing, tgt_dups = _index_parallel_rows(tgt_rows, id_field=id_field)

    missing_in_tgt = sorted(set(src_map) - set(tgt_map))
    missing_in_src = sorted(set(tgt_map) - set(src_map))
    common = sorted(set(src_map) & set(tgt_map))
    mismatches = []
    for k in common:
        a = src_map[k].get(label_field)
        b = tgt_map[k].get(label_field)
        if a != b:
            mismatches.append({"id_suffix": k, "src": a, "tgt": b})

    hard_fail = bool(
        src_errs
        or tgt_errs
        or src_missing
        or tgt_missing
        or src_dups
        or tgt_dups
        or missing_in_tgt
        or missing_in_src
        or mismatches
    )
    return {
        "src": str(src_path),
        "tgt": str(tgt_path),
        "n_common": len(common),
        "src_missing_id_rows": src_missing,
        "tgt_missing_id_rows": tgt_missing,
        "src_duplicate_id_suffixes": src_dups[:10],
        "tgt_duplicate_id_suffixes": tgt_dups[:10],
        "missing_in_tgt": len(missing_in_tgt),
        "missing_in_src": len(missing_in_src),
        "n_label_mismatches": len(mismatches),
        "mismatch_sample": mismatches[:10],
        "malformed": {"src": src_errs[:10], "tgt": tgt_errs[:10]},
        "passed": not hard_fail,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit JSONL datasets for scientific redlines.")
    ap.add_argument("--input", type=Path, help="Single JSONL file to audit.")
    ap.add_argument("--splits", nargs="+", type=Path, help="Split JSONL files to check for cross-split leakage.")
    ap.add_argument("--parallel", nargs=2, type=Path, metavar=("SRC", "TGT"), help="Parallel JSONL pair to align-check.")
    ap.add_argument("--id-field", default="id")
    ap.add_argument("--text-field", default="question")
    ap.add_argument("--label-field", default="answer")
    ap.add_argument("--stratum-field", default="difficulty")
    ap.add_argument("--min-stratum-frac", type=float, default=0.05)
    ap.add_argument("--json", action="store_true", help="Print machine-readable JSON summary.")
    args = ap.parse_args()

    if not any([args.input, args.splits, args.parallel]):
        ap.error("specify at least one of --input, --splits, or --parallel")

    report: dict = {"passed": True}
    if args.input:
        res = audit_single(
            args.input,
            id_field=args.id_field,
            text_field=args.text_field,
            label_field=args.label_field,
            stratum_field=args.stratum_field or None,
            min_stratum_frac=args.min_stratum_frac,
        )
        report["single"] = res
        report["passed"] = report["passed"] and res["passed"]
    if args.splits:
        res = audit_splits(args.splits, id_field=args.id_field, text_field=args.text_field)
        report["splits"] = res
        report["passed"] = report["passed"] and res["passed"]
    if args.parallel:
        res = audit_parallel(
            args.parallel[0],
            args.parallel[1],
            id_field=args.id_field,
            label_field=args.label_field,
        )
        report["parallel"] = res
        report["passed"] = report["passed"] and res["passed"]

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        if "single" in report:
            s = report["single"]
            status = "PASS" if s["passed"] else "FAIL"
            print(
                f"[{status}] {s['file']}: rows={s['n_rows']}, unique_ids={s['n_unique_ids']}, "
                f"dup_id_rows={s['n_duplicate_id_rows']}, malformed={len(s['malformed_json_lines'])}"
            )
            print(f"  labels={s['label_distribution']} (max_dev={s['max_label_dev_from_uniform']:.1%})")
            for w in s["warnings"]:
                print(f"  WARNING: {w}")
        if "splits" in report:
            sp = report["splits"]
            status = "PASS" if sp["passed"] else "FAIL"
            print(f"[{status}] cross-split leakage check ({len(sp['splits'])} files): overlaps={sp['overlaps']}")
        if "parallel" in report:
            pa = report["parallel"]
            status = "PASS" if pa["passed"] else "FAIL"
            print(
                f"[{status}] parallel alignment: common={pa['n_common']}, "
                f"missing_tgt={pa['missing_in_tgt']}, missing_src={pa['missing_in_src']}, "
                f"label_mismatches={pa['n_label_mismatches']}, "
                f"dup_suffixes=(src:{len(pa['src_duplicate_id_suffixes'])}, tgt:{len(pa['tgt_duplicate_id_suffixes'])}), "
                f"missing_ids=(src:{pa['src_missing_id_rows']}, tgt:{pa['tgt_missing_id_rows']})"
            )
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
