"""Locust load test suite for Dockerized ClaimAI using synthetic data and mocked LLM inference."""
from __future__ import annotations

import io
import uuid

from locust import HttpUser, between, task
from reportlab.pdfgen import canvas


def _build_synthetic_policy_pdf() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    lines = [
        "SYNTHETIC TEST DATA - LOCUST LOAD BENCHMARK",
        "POLICY SCHEDULE & WORDINGS",
        "Insurer: Star Shield Synthetic Health Insurance",
        "Policy Number: SYN-LOCUST-2026",
        "Policy Period: 2026-01-01 to 2026-12-31",
        "Sum Insured: INR 500000",
        "Co-payment: 10%",
        "Deductible: INR 5000",
        "Room Rent Limit: 1% of Sum Insured",
        "Pre-hospitalization: 30 days",
        "Post-hospitalization: 60 days",
        "Day care Procedures: Covered",
    ]
    y = 780
    for line in lines:
        c.drawString(42, y, line)
        y -= 18
    c.save()
    return buf.getvalue()


SYNTHETIC_POLICY_BYTES = _build_synthetic_policy_pdf()


class ClaimAILoadUser(HttpUser):
    """Simulates authenticated policyholder traffic across DB, ONNX RAG, and Claim Engine (Mocked LLM)."""

    wait_time = between(0.05, 0.20)

    def on_start(self) -> None:
        uid = uuid.uuid4().hex[:10]
        self.email = f"locust.{uid}@claimai-qa.in"
        self.password = "LocustPass@2026!"
        self.headers = {"X-Benchmark-Mode": "mode_a"}
        self.policy_id: str | None = None
        self.claim_id: str | None = None
        self.conversation_id: str | None = None

        self.client.post(
            "/api/v1/auth/register",
            json={"email": self.email, "password": self.password, "full_name": f"Locust User {uid}"},
            headers=self.headers,
            name="/api/v1/auth/register",
        )
        login_res = self.client.post(
            "/api/v1/auth/login",
            json={"email": self.email, "password": self.password},
            headers=self.headers,
            name="/api/v1/auth/login",
        )
        if login_res.status_code == 200:
            token = login_res.json()["access_token"]
            self.headers["Authorization"] = f"Bearer {token}"

            pol_res = self.client.post(
                "/api/v1/policies/upload",
                files={"file": (f"policy_{uid}.pdf", SYNTHETIC_POLICY_BYTES, "application/pdf")},
                headers=self.headers,
                name="/api/v1/policies/upload",
            )
            if pol_res.status_code == 201:
                self.policy_id = pol_res.json()["id"]

            clm_res = self.client.post(
                "/api/v1/claims",
                json={
                    "policy_id": self.policy_id,
                    "category": "hospitalization_reimbursement",
                    "patient_name": "Synthetic Locust Patient",
                    "hospital_name": "Sunrise Synthetic Hospital",
                    "diagnosis_summary": "Acute Dengue Fever",
                    "treatment_date": "2026-05-10",
                    "claimed_amount_inr": 65000,
                },
                headers=self.headers,
                name="/api/v1/claims [POST]",
            )
            if clm_res.status_code == 201:
                self.claim_id = clm_res.json()["id"]

            conv_res = self.client.post(
                "/api/v1/chat/conversations",
                json={"title": "Locust RAG Session", "policy_id": self.policy_id},
                headers=self.headers,
                name="/api/v1/chat/conversations [POST]",
            )
            if conv_res.status_code == 201:
                self.conversation_id = conv_res.json()["id"]

    @task(4)
    def get_dashboard_summary(self) -> None:
        self.client.get("/api/v1/dashboard/summary", headers=self.headers, name="/api/v1/dashboard/summary")

    @task(3)
    def list_policies_and_claims(self) -> None:
        self.client.get("/api/v1/policies", headers=self.headers, name="/api/v1/policies")
        self.client.get("/api/v1/claims", headers=self.headers, name="/api/v1/claims [GET]")

    @task(2)
    def list_documents_and_health(self) -> None:
        self.client.get("/api/v1/documents", headers=self.headers, name="/api/v1/documents")
        self.client.get("/api/v1/health/ready", headers=self.headers, name="/api/v1/health/ready")

    @task(2)
    def ask_rag_chatbot_mocked_llm(self) -> None:
        if not self.conversation_id:
            return
        self.client.post(
            f"/api/v1/chat/conversations/{self.conversation_id}/ask",
            json={
                "question": "What is my sum insured, co-payment, and room rent limit?",
                "retrieval_mode": "hybrid_rerank",
            },
            headers=self.headers,
            name="/api/v1/chat/conversations/{id}/ask [MockLLM+ONNX]",
        )

    @task(1)
    def assess_claim_mocked_llm(self) -> None:
        if not self.claim_id:
            return
        self.client.post(
            "/api/v1/claims/assess",
            json={"claim_id": self.claim_id},
            headers=self.headers,
            name="/api/v1/claims/assess [LangGraph+MockLLM]",
        )
