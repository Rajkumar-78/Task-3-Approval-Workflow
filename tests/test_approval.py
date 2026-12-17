from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)

def test_approved_and_rejected_runs():
    first = client.post("/runs",json={"goal":"Draft an email to sales head"}).json()
    approved = client.post(f"/actions/{first['pending_action_id']}/approve",json={"reviewer":"reviewer-1"})
    assert approved.status_code == 200
    assert approved.json()["run_status"] == "success"
    second = client.post("/runs",json={"goal":"Update CRM customer status"}).json()
    rejected = client.post(f"/actions/{second['pending_action_id']}/reject",json={"reviewer":"reviewer-2"})
    assert rejected.status_code == 200
    assert rejected.json()["run_status"] == "rejected"
    assert "rejected" in rejected.json()["agent_report"].lower()

def test_history_endpoints():
    created = client.post("/runs",json={"goal":"Draft an email"}).json()
    assert client.get("/runs").status_code == 200
    detail = client.get(f"/runs/{created['run_id']}")
    assert detail.status_code == 200
    assert detail.json()["status"] == "paused"
