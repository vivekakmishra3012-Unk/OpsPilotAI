"""Live End-to-End API & Cross-Tenant Security Verification Script.

Run once PostgreSQL (+ optional Qdrant/Redis) is up and migrations + seed are applied:
    backend/.venv/Scripts/python.exe scripts/verify_live_stack.py
"""

import sys
import uuid
from pathlib import Path

import httpx

API_BASE = "http://127.0.0.1:8000/api/v1"
ROOT = Path(__file__).resolve().parent.parent


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        print(f"FAIL: {msg}")
        sys.exit(1)
    print(f"PASS: {msg}")


def main() -> None:
    with httpx.Client(base_url=API_BASE, timeout=20.0) as client:
        # 1. Health check
        h = client.get("/health")
        _assert(h.status_code == 200, "GET /health returned 200")
        deps = h.json()["dependencies"]
        _assert(
            deps["postgres"]["status"] == "healthy",
            "PostgreSQL is healthy (start Docker Compose or configure Neon DATABASE_URL)",
        )

        # 2. Register Org A & Org B users
        suffix = uuid.uuid4().hex[:6]
        reg_a = client.post(
            "/auth/register",
            json={
                "email": f"org_a_{suffix}@example.com",
                "password": "StrongPassword!2026",
                "full_name": "Engineer A",
                "organization_name": f"Plant A {suffix}",
            },
        )
        _assert(reg_a.status_code == 201, "Registered Org A user & org")
        tok_a = reg_a.json()["access_token"]
        org_a = reg_a.json()["user"]["memberships"][0]["organization_id"]
        hdr_a = {"Authorization": f"Bearer {tok_a}", "X-Organization-Id": org_a}

        reg_b = client.post(
            "/auth/register",
            json={
                "email": f"org_b_{suffix}@example.com",
                "password": "StrongPassword!2026",
                "full_name": "Engineer B",
                "organization_name": f"Plant B {suffix}",
            },
        )
        _assert(reg_b.status_code == 201, "Registered Org B user & org")
        tok_b = reg_b.json()["access_token"]
        org_b = reg_b.json()["user"]["memberships"][0]["organization_id"]
        hdr_b = {"Authorization": f"Bearer {tok_b}", "X-Organization-Id": org_b}

        # 3. Create Equipment M-102 in Org A + negative cross-tenant read check from Org B
        eq = client.post(
            "/equipment",
            headers=hdr_a,
            json={"equipment_code": "M-102", "name": "Induction Motor", "category": "motor"},
        )
        _assert(eq.status_code == 201, "Created equipment M-102 in Org A")
        eq_id = eq.json()["id"]

        cross = client.get(f"/equipment/{eq_id}", headers=hdr_b)
        _assert(cross.status_code == 404, "Cross-tenant Org B -> Org A equipment blocked (404)")

        # 4. Upload synthetic sensor CSV & verify deterministic anomaly detection
        csv_path = ROOT / "datasets" / "synthetic" / "M-102_vibration_sample.csv"
        with csv_path.open("rb") as f:
            ds = client.post(
                "/sensors/datasets",
                headers=hdr_a,
                data={"equipment_id": eq_id, "name": "M-102 Smoke CSV"},
                files={"file": ("M-102_vibration_sample.csv", f, "text/csv")},
            )
        _assert(ds.status_code == 201, "Uploaded & analyzed M-102 sensor CSV")
        ds_id = ds.json()["id"]
        _assert((ds.json()["latest_anomaly_count"] or 0) > 0, "Detected injected vibration anomaly")

        # 5. Run LangGraph Investigation -> HITL Pause -> Approve -> Idempotent WO
        inv = client.post(
            "/investigations",
            headers=hdr_a,
            json={
                "query": "Investigate high radial vibration on M-102",
                "equipment_id": eq_id,
                "sensor_dataset_id": ds_id,
                "propose_work_order": True,
            },
        )
        _assert(inv.status_code == 201, "Started LangGraph investigation")
        _assert(inv.json()["status"] == "awaiting_approval", "Investigation paused at HITL gate")
        app_id = inv.json()["pending_approval_id"]
        _assert(app_id is not None, "Pending approval record created")

        dec = client.post(
            f"/approvals/{app_id}/decision",
            headers=hdr_a,
            json={"decision": "approved_with_edits", "edits": {"priority": "critical"}},
        )
        _assert(dec.status_code == 200, "Approved proposed work order & resumed LangGraph")

        # Double-approve must return 409 Conflict
        dup = client.post(
            f"/approvals/{app_id}/decision",
            headers=hdr_a,
            json={"decision": "approved"},
        )
        _assert(dup.status_code == 409, "Duplicate approval blocked (409 Conflict)")

        # Verify exactly 1 work order created in Org A
        wos = client.get("/work-orders", headers=hdr_a)
        _assert(wos.status_code == 200 and len(wos.json()) == 1, "Exactly 1 AI work order created")
        _assert(wos.json()[0]["priority"] == "critical", "Human edit (priority=critical) applied")

        # Verify Dashboard live SQL aggregates
        dash = client.get("/dashboard/summary", headers=hdr_a)
        _assert(dash.status_code == 200, "GET /dashboard/summary returned 200")
        _assert(dash.json()["total_equipment"] == 1, "Dashboard reflects 1 live equipment")
        _assert(dash.json()["open_work_orders"] == 1, "Dashboard reflects 1 live open work order")

        print("\nALL LIVE END-TO-END CHECKS PASSED!")


if __name__ == "__main__":
    main()
