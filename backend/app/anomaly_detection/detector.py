from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from difflib import SequenceMatcher
from typing import Any

import numpy as np
from sklearn.ensemble import IsolationForest


@dataclass
class InvoiceRecord:
    document_id: str
    file_hash: str
    invoice_number: str | None = None
    patient_name: str | None = None
    invoice_date: date | None = None
    admission_date: date | None = None
    discharge_date: date | None = None
    subtotal_inr: Decimal | None = None
    tax_inr: Decimal | None = None
    discount_inr: Decimal | None = None
    total_amount_inr: Decimal | None = None
    line_items: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class AnomalyFindingItem:
    document_id: str | None
    detector_type: str  # deterministic | ml
    anomaly_type: str
    severity: str  # low | medium | high
    description: str
    score: float | None = None
    details: dict[str, Any] = field(default_factory=dict)


def run_deterministic_anomaly_checks(records: list[InvoiceRecord]) -> list[AnomalyFindingItem]:
    """Run deterministic billing and consistency checks. Never accuses fraud."""
    findings: list[AnomalyFindingItem] = []
    seen_hashes: dict[str, str] = {}
    seen_invoices: dict[str, str] = {}
    patient_names: set[str] = set()

    for rec in records:
        if rec.file_hash in seen_hashes:
            findings.append(
                AnomalyFindingItem(
                    document_id=rec.document_id,
                    detector_type="deterministic",
                    anomaly_type="duplicate_file_hash",
                    severity="high",
                    description="Uploaded file has an identical SHA-256 hash to another document in this claim.",
                    details={"duplicate_of": seen_hashes[rec.file_hash]},
                )
            )
        else:
            seen_hashes[rec.file_hash] = rec.document_id

        if rec.invoice_number:
            inv_norm = rec.invoice_number.strip().upper()
            if inv_norm in seen_invoices:
                findings.append(
                    AnomalyFindingItem(
                        document_id=rec.document_id,
                        detector_type="deterministic",
                        anomaly_type="duplicate_invoice_number",
                        severity="high",
                        description=f"Duplicate invoice number '{inv_norm}' detected.",
                        details={"duplicate_of": seen_invoices[inv_norm]},
                    )
                )
            else:
                seen_invoices[inv_norm] = rec.document_id

        if rec.total_amount_inr is not None and rec.total_amount_inr < 0:
            findings.append(
                AnomalyFindingItem(
                    document_id=rec.document_id,
                    detector_type="deterministic",
                    anomaly_type="negative_amount",
                    severity="high",
                    description=f"Negative total amount ({rec.total_amount_inr}) detected.",
                )
            )

        if (
            rec.subtotal_inr is not None
            and rec.total_amount_inr is not None
            and rec.tax_inr is not None
        ):
            disc = rec.discount_inr or Decimal("0.00")
            expected = rec.subtotal_inr + rec.tax_inr - disc
            if abs(expected - rec.total_amount_inr) > Decimal("2.00"):
                findings.append(
                    AnomalyFindingItem(
                        document_id=rec.document_id,
                        detector_type="deterministic",
                        anomaly_type="invoice_total_mismatch",
                        severity="medium",
                        description=(
                            f"Invoice total ({rec.total_amount_inr}) differs from "
                            f"subtotal + tax - discount ({expected})."
                        ),
                    )
                )

        if rec.admission_date and rec.discharge_date and rec.discharge_date < rec.admission_date:
            findings.append(
                AnomalyFindingItem(
                    document_id=rec.document_id,
                    detector_type="deterministic",
                    anomaly_type="invalid_admission_discharge_dates",
                    severity="high",
                    description="Discharge date precedes admission date.",
                )
            )

        if rec.patient_name:
            patient_names.add(rec.patient_name.strip().lower())

        # Check repeated identical line items within the same invoice
        seen_lines: set[tuple[str, str]] = set()
        for li in rec.line_items:
            desc = str(li.get("description", "")).strip().lower()
            amt = str(li.get("amount_str", "")).strip()
            if desc and amt and (desc, amt) in seen_lines:
                findings.append(
                    AnomalyFindingItem(
                        document_id=rec.document_id,
                        detector_type="deterministic",
                        anomaly_type="repeated_line_item",
                        severity="medium",
                        description=f"Repeated line item '{desc}' with identical amount {amt} on invoice.",
                    )
                )
            seen_lines.add((desc, amt))

    if len(patient_names) > 1:
        findings.append(
            AnomalyFindingItem(
                document_id=None,
                detector_type="deterministic",
                anomaly_type="patient_name_inconsistency",
                severity="medium",
                description=f"Multiple distinct patient names found across claim documents: {sorted(patient_names)}",
            )
        )

    return findings


def run_ml_anomaly_checks(
    records: list[InvoiceRecord],
    reference_amounts: list[float] | None = None,
) -> list[AnomalyFindingItem]:
    """ML-assisted outlier & fuzzy duplicate detection using Isolation Forest + SequenceMatcher."""
    findings: list[AnomalyFindingItem] = []

    # Fuzzy invoice number similarity
    inv_list = [(r.document_id, r.invoice_number.strip().upper()) for r in records if r.invoice_number]
    for i in range(len(inv_list)):
        for j in range(i + 1, len(inv_list)):
            id1, n1 = inv_list[i]
            id2, n2 = inv_list[j]
            if n1 != n2:
                sim = SequenceMatcher(None, n1, n2).ratio()
                if sim >= 0.88:
                    findings.append(
                        AnomalyFindingItem(
                            document_id=id2,
                            detector_type="ml",
                            anomaly_type="fuzzy_duplicate_invoice",
                            severity="low",
                            score=round(sim, 4),
                            description=f"Invoice number '{n2}' is highly similar ({sim:.2f}) to '{n1}'.",
                            details={"matched_document_id": id1},
                        )
                    )

    # Isolation Forest on amount distribution when enough samples exist
    amounts = [float(r.total_amount_inr) for r in records if r.total_amount_inr is not None]
    pool = (reference_amounts or []) + amounts
    if len(pool) >= 10 and amounts:
        X_train = np.array(pool, dtype=float).reshape(-1, 1)
        clf = IsolationForest(contamination=0.05, random_state=42)
        clf.fit(X_train)
        for rec in records:
            if rec.total_amount_inr is None:
                continue
            val = np.array([[float(rec.total_amount_inr)]], dtype=float)
            pred = int(clf.predict(val)[0])
            score = float(clf.decision_function(val)[0])
            if pred == -1:
                findings.append(
                    AnomalyFindingItem(
                        document_id=rec.document_id,
                        detector_type="ml",
                        anomaly_type="statistical_amount_outlier",
                        severity="low",
                        score=round(abs(score), 4),
                        description=f"Billed amount ₹{rec.total_amount_inr} flagged as a statistical outlier for human review.",
                    )
                )

    return findings
