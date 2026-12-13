from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas


def _pdf(lines: list[str]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 780
    for line in lines:
        c.drawString(40, y, line)
        y -= 18
    c.save()
    return buf.getvalue()


@pytest.mark.integration
def test_full_claim_lifecycle_api(client: TestClient) -> None:
    # 1. Register & Login
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "journey@example.com", "password": "Password123!", "full_name": "Meera Nair"},
    )
    assert reg.status_code == 201
    token = client.post(
        "/api/v1/auth/login", json={"email": "journey@example.com", "password": "Password123!"}
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Upload Policy
    pol_bytes = _pdf(
        [
            "POLICY SCHEDULE",
            "Insurer: NivaRaksha General Insurance",
            "Policy Number: POL-INT-101",
            "Policy Period: 2026-01-01 to 2026-12-31",
            "Sum Insured: INR 500000",
            "Co-payment: 10%",
            "Deductible: INR 5000",
            "Room Rent Limit: 1% of Sum Insured",
        ]
    )
    pol_resp = client.post(
        "/api/v1/policies/upload",
        headers=headers,
        files={"file": ("policy.pdf", pol_bytes, "application/pdf")},
    )
    assert pol_resp.status_code == 201
    policy_id = pol_resp.json()["id"]

    # 3. Upload Invoice Document & Verify Extraction Edit
    inv_bytes = _pdf(
        [
            "HOSPITAL BILL",
            "Hospital Name: Metro Heart Institute",
            "Patient Name: Meera Nair",
            "Invoice No: INV-991",
            "Grand Total: INR 55000",
        ]
    )
    doc_resp = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("bill.pdf", inv_bytes, "application/pdf")},
    )
    assert doc_resp.status_code == 201
    doc_id = doc_resp.json()["id"]

    extractions = client.get(f"/api/v1/documents/{doc_id}/extractions", headers=headers).json()
    assert len(extractions) >= 2
    edit_resp = client.patch(
        f"/api/v1/documents/{doc_id}/extractions/{extractions[0]['id']}",
        headers=headers,
        json={"field_value": extractions[0]["field_value"], "is_verified": True},
    )
    assert edit_resp.status_code == 200

    # 4. Create Claim, Attach Doc, Run LangGraph Assessment
    clm = client.post(
        "/api/v1/claims",
        headers=headers,
        json={
            "policy_id": policy_id,
            "category": "hospitalization_reimbursement",
            "patient_name": "Meera Nair",
            "claimed_amount_inr": 55000,
        },
    ).json()
    claim_id = clm["id"]

    att = client.post(
        f"/api/v1/claims/{claim_id}/documents",
        headers=headers,
        json={"document_id": doc_id},
    )
    assert att.status_code == 200

    assess = client.post("/api/v1/claims/assess", headers=headers, json={"claim_id": claim_id})
    assert assess.status_code == 200
    assert assess.json()["readiness_score"] is not None

    detail = client.get(f"/api/v1/claims/{claim_id}", headers=headers).json()
    assert detail["calculation"]["estimated_reimbursement_inr"] == 45000.0

    # 5. Download PDF Report
    pdf_rep = client.get(f"/api/v1/claims/{claim_id}/report/pdf", headers=headers)
    assert pdf_rep.status_code == 200
    assert pdf_rep.content.startswith(b"%PDF")

    # 6. Generate Appeal
    app_resp = client.post(
        "/api/v1/appeals",
        headers=headers,
        json={"claim_id": claim_id, "stated_rejection_reason": "Room rent capping applied"},
    )
    assert app_resp.status_code == 201
    appeal_id = app_resp.json()["id"]
    app_pdf = client.get(f"/api/v1/appeals/{appeal_id}/pdf", headers=headers)
    assert app_pdf.status_code == 200

    # 7. Conversational Assistant with Citations
    conv = client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"title": "Policy Q&A", "policy_id": policy_id},
    ).json()
    ask = client.post(
        f"/api/v1/chat/conversations/{conv['id']}/ask",
        headers=headers,
        json={"question": "What is my room rent limit?"},
    )
    assert ask.status_code == 200
    assert len(ask.json()["citations"]) >= 1
    msgs = client.get(f"/api/v1/chat/conversations/{conv['id']}/messages", headers=headers)
    assert msgs.status_code == 200
    fb = client.post(
        f"/api/v1/chat/messages/{ask.json()['message_id']}/feedback",
        headers=headers,
        json={"rating": 5},
    )
    assert fb.status_code == 200

    # 8. Dashboard, Profile, Policy Compare, Documents List, Evaluations & Benchmarks
    dash = client.get("/api/v1/dashboard/summary", headers=headers)
    assert dash.status_code == 200
    assert dash.json()["total_claims"] == 1

    prof = client.patch(
        "/api/v1/users/me/profile",
        headers=headers,
        json={"city": "Pune", "state": "Maharashtra"},
    )
    assert prof.status_code == 200
    assert prof.json()["city"] == "Pune"

    pol2_resp = client.post(
        "/api/v1/policies/upload",
        headers=headers,
        files={"file": ("policy2.pdf", pol_bytes + b"\n", "application/pdf")},
    )
    assert pol2_resp.status_code == 201
    cmp_resp = client.post(
        "/api/v1/policies/compare",
        headers=headers,
        json={"policy_ids": [policy_id, pol2_resp.json()["id"]]},
    )
    assert cmp_resp.status_code == 200

    assert client.get("/api/v1/policies", headers=headers).status_code == 200
    assert client.get(f"/api/v1/policies/{policy_id}", headers=headers).status_code == 200
    assert client.get("/api/v1/documents", headers=headers).status_code == 200
    assert client.get(f"/api/v1/documents/{doc_id}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/documents/{doc_id}/file", headers=headers).status_code == 200
    assert client.get("/api/v1/appeals", headers=headers).status_code == 200
    assert client.get("/api/v1/notifications", headers=headers).status_code == 200
    assert client.delete(f"/api/v1/chat/conversations/{conv['id']}", headers=headers).status_code == 204

