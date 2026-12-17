from datetime import UTC, datetime

import pytest

from assistant.agents.supervisor import route
from assistant.core.errors import LLMUnavailable
from assistant.domain.schemas import EventIn
from assistant.llm.providers import FakeProvider
from assistant.llm.types import LLMResponse, ToolCall


def tool_use(name, args, call_id="c1"):
    return LLMResponse(tool_calls=[ToolCall(call_id, name, args)], stop_reason="tool_use")


def last_tool_result(fake):
    return fake.requests[-1]["messages"][-1]["content"][0]


def test_agent_creates_task_with_low_risk_tool(c, fake):
    fake.responses += [tool_use("create_task", {"title": "Buy milk", "subtasks": ["Find shop"]}), "Done!"]
    result = c.runner.run(c.agents.get("task"), "add a task to buy milk")
    assert result.reply == "Done!" and result.steps == 2 and result.tool_calls[0]["ok"]
    assert sorted(t["title"] for t in c.tasks.all()) == ["Buy milk", "Find shop"]
    assert [m["role"] for m in c.conversations.messages(result.conversation_id)] == ["user", "assistant"]


def test_high_risk_tool_needs_approval_then_applies_once(c, fake):
    ev = c.calendar.create(EventIn(title="Sync", start=datetime(2026, 3, 5, 10, tzinfo=UTC),
                                   end=datetime(2026, 3, 5, 11, tzinfo=UTC)))
    fake.responses += [tool_use("update_event", {"id": ev["id"], "title": "Moved"}), "Waiting for approval."]
    result = c.runner.run(c.agents.get("calendar"), "rename the sync")
    assert '"proposed"' in last_tool_result(fake)["content"]
    assert c.calendar.get(ev["id"])["title"] == "Sync"  # not changed yet
    approval_id = result.approvals[0]
    c.approvals.apply(approval_id, c)
    assert c.calendar.get(ev["id"])["title"] == "Moved"
    assert c.approvals.apply(approval_id, c)["status"] == "applied"  # second apply is harmless


def test_dry_run_changes_nothing(c, fake):
    fake.responses += [tool_use("create_task", {"title": "X"}), "ok"]
    c.runner.run(c.agents.get("task"), "add X", write_mode="dry_run")
    assert c.tasks.all() == []
    assert '"preview"' in last_tool_result(fake)["content"]


def test_invalid_arguments_go_back_to_the_model(c, fake):
    fake.responses += [tool_use("create_task", {"title": "X", "bogus": 1}), "sorry"]
    c.runner.run(c.agents.get("task"), "add X")
    block = last_tool_result(fake)
    assert block["is_error"] and "Invalid arguments" in block["content"]


def test_unknown_tool_and_max_steps(c, fake):
    c.settings.agent_max_steps = 2
    fake.responses += [tool_use("nope", {}), tool_use("nope", {})]
    result = c.runner.run(c.agents.get("general"), "hi")
    assert result.stop_reason == "max_steps" and "maximum number of steps" in result.reply


def test_personal_data_is_masked_before_the_model(c, fake):
    fake.responses.append("Noted [[EMAIL_1]]")
    result = c.runner.run(c.agents.get("general"), "my email is asha@example.com")
    assert "asha@example.com" not in str(fake.requests[0]["messages"])
    assert result.reply == "Noted asha@example.com"


def test_docs_reply_without_citation_gets_a_warning(c, fake):
    fake.responses.append("The budget is 40k.")
    assert "cites no document" in c.runner.run(c.agents.get("docs"), "budget?").reply


def test_missing_key_fails_before_saving(tmp_path):
    from assistant.config.settings import Settings
    from assistant.container import Container

    c = Container(Settings(_env_file=None, data_dir=tmp_path))
    with pytest.raises(LLMUnavailable):
        c.runner.run(c.agents.get("general"), "hi")
    assert c.conversations.all() == []


def test_supervisor_routing():
    assert route("add a task to call mom") == "task"
    assert route("am I free tomorrow for a meeting?") == "calendar"
    assert route("what does the beacon report say?") == "docs"
    assert route("remember that I prefer tea") == "personalized"
    assert route("hello there") == "general"


def test_fake_provider_records_requests():
    fake = FakeProvider(["hi"])
    assert fake.complete(model="m", system="", messages=[], tools=[], max_tokens=10).text == "hi"
    assert len(fake.requests) == 1
