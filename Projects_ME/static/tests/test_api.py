from fastapi.testclient import TestClient

from assistant.api.app import create_app
from assistant.llm.types import LLMResponse, ToolCall


def test_health_is_public_and_hides_secrets(c):
    r = TestClient(create_app(c)).get("/v1/health")
    assert r.status_code == 200 and r.json()["llm_key_configured"] is False


def test_token_required(c):
    anon = TestClient(create_app(c))
    assert anon.get("/v1/tasks").status_code == 401
    assert anon.get("/v1/tasks", headers={"Authorization": "Bearer wrong"}).json()["error"]["code"] == "unauthorized"


def test_non_local_host_refused(client):
    assert client.get("/v1/tasks", headers={"Host": "evil.example.com"}).status_code == 403


def test_task_crud_over_http(client):
    created = client.post("/v1/tasks", json={"title": "Plan trip", "due": "2026-03-10T09:00:00+05:30"})
    assert created.status_code == 201
    tid = created.json()["id"]
    assert client.patch(f"/v1/tasks/{tid}", json={"priority": "high"}).json()["priority"] == "high"
    assert client.post(f"/v1/tasks/{tid}/complete").json()["status"] == "done"
    assert client.delete(f"/v1/tasks/{tid}").status_code == 204
    missing = client.get(f"/v1/tasks/{tid}")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"


def test_validation_errors(client):
    assert client.post("/v1/tasks", json={"title": "x", "due": "2026-03-10T09:00:00"}).status_code == 422  # naive
    assert client.post("/v1/tasks", json={"title": "x", "extra": 1}).status_code == 422
    r = client.patch("/v1/events/none", json={"title": "x"})
    assert r.status_code == 404
    bad_event = client.post("/v1/events", json={"title": "x", "start": "2026-03-05T10:00:00+05:30",
                                                "end": "2026-03-05T09:00:00+05:30"})
    assert bad_event.status_code == 422 and bad_event.json()["error"]["code"] == "validation_error"


def test_files_boundary_over_http(client):
    assert client.put("/v1/files/main/write?path=a.txt", json={"content": "hi"}).status_code == 200
    assert client.get("/v1/files/main/read?path=a.txt").json()["content"] == "hi"
    assert client.get("/v1/files/main/read?path=../../x").status_code == 403


def test_ask_and_approve_flow(client, fake, c):
    fake.responses += [LLMResponse(tool_calls=[ToolCall("c1", "create_task", {"title": "Call mom"})],
                                   stop_reason="tool_use"), "Proposed."]
    r = client.post("/v1/ask", json={"message": "add a task to call mom", "write_mode": "propose"})
    body = r.json()
    assert r.status_code == 200 and body["route"] == "task"
    approval_id = body["result"]["approvals"][0]
    assert client.get("/v1/approvals?status=pending").json()[0]["id"] == approval_id
    assert client.post(f"/v1/approvals/{approval_id}/apply").json()["status"] == "applied"
    assert client.get("/v1/tasks").json()[0]["title"] == "Call mom"


def test_jobs_endpoints(client):
    assert client.post("/v1/jobs", json={"kind": "nope"}).status_code == 400
    job = client.post("/v1/knowledge/index", json={"workspace": "main"})
    assert job.status_code == 202
    assert client.post(f"/v1/jobs/{job.json()['id']}/cancel").json()["status"] == "cancelled"


def test_workflow_endpoints(client):
    flow = {"name": "daily", "steps": [{"action": "note.create", "args": {"title": "Daily log"}}]}
    assert client.post("/v1/workflows", json=flow).status_code == 201
    assert client.post("/v1/workflows/daily/run", json={}).status_code == 409
    client.post("/v1/workflows/daily/approve")
    assert client.post("/v1/workflows/daily/run", json={}).json()["status"] == "done"
