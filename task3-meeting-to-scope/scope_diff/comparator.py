from __future__ import annotations

import re

from app.schemas import ScopeDiffReport, StructuredRequirement


def _keywords(text: str) -> set[str]:
    stop = {"the", "and", "for", "with", "that", "this", "from", "will", "must", "need", "client", "requirement", "added", "modified", "removed"}
    return {t for t in re.findall(r"[a-z0-9_]+", text.lower()) if len(t) > 3 and t not in stop}


def compare_against_approved_baseline(
    *,
    baseline_scope_version_id: str,
    revised_scope_version_id: str,
    baseline_requirements: list[StructuredRequirement],
    baseline_delivery: str,
    baseline_likely_hours: float,
    followup_requirements: list[StructuredRequirement],
    followup_delivery: str,
    revised_likely_hours: float,
) -> ScopeDiffReport:
    """
    Compare a follow-up meeting strictly against the HUMAN-APPROVED baseline scope.
    Detects added, modified, removed, out-of-scope requests, and delivery timeline shifts.
    """
    added: list[str] = []
    modified: list[str] = []
    removed: list[str] = []
    out_of_scope: list[str] = []
    delivery_changes: list[str] = []

    base_kw_map = [(r, _keywords(r.description)) for r in baseline_requirements]
    matched_base_codes: set[str] = set()

    for freq in followup_requirements:
        low = freq.description.lower()
        if "out of scope" in low or freq.estimate_status == "out_of_scope":
            out_of_scope.append(f"{freq.req_code}: {freq.description}")
            continue

        if "removed requirement" in low or re.search(r"\bremove\b", low):
            f_kws = _keywords(freq.description)
            best = max(base_kw_map, key=lambda pair: len(f_kws & pair[1]), default=None)
            if best and len(f_kws & best[1]) >= 1:
                matched_base_codes.add(best[0].req_code)
                removed.append(f"Removed {best[0].req_code}: {best[0].description} -> {freq.description}")
            else:
                removed.append(freq.description)
            continue

        if "modified requirement" in low or re.search(r"\binstead of|now need|updated?\b", low):
            f_kws = _keywords(freq.description)
            best = max(base_kw_map, key=lambda pair: len(f_kws & pair[1]), default=None)
            if best and len(f_kws & best[1]) >= 1:
                matched_base_codes.add(best[0].req_code)
                modified.append(f"Modified {best[0].req_code}: '{best[0].description}' -> '{freq.description}'")
            else:
                modified.append(freq.description)
            continue

        # Check overlap with baseline to see if genuinely new
        f_kws = _keywords(freq.description)
        best = max(base_kw_map, key=lambda pair: len(f_kws & pair[1]), default=None)
        if best and len(f_kws & best[1]) >= 3:
            matched_base_codes.add(best[0].req_code)
        else:
            added.append(f"{freq.req_code}: {freq.description}")

    if followup_delivery and baseline_delivery and followup_delivery.lower() != baseline_delivery.lower():
        delivery_changes.append(f"Delivery expectation changed from '{baseline_delivery}' to '{followup_delivery}'.")

    delta = round(revised_likely_hours - baseline_likely_hours, 2)
    summary = (
        f"Compared against human-approved baseline {baseline_scope_version_id}: "
        f"{len(added)} added, {len(modified)} modified, {len(removed)} removed, "
        f"{len(out_of_scope)} out-of-scope, {len(delivery_changes)} delivery change(s). "
        f"Estimated effort delta: {delta:+.1f} likely hours."
    )

    return ScopeDiffReport(
        baseline_scope_version_id=baseline_scope_version_id,
        revised_scope_version_id=revised_scope_version_id,
        added_requirements=added,
        modified_requirements=modified,
        removed_requirements=removed,
        out_of_scope_requests=out_of_scope,
        changed_delivery_expectations=delivery_changes,
        old_likely_hours=baseline_likely_hours,
        new_likely_hours=revised_likely_hours,
        delta_likely_hours=delta,
        summary=summary,
    )
