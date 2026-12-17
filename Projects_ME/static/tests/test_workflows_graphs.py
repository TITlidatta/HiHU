import json

import pytest

from assistant.core.errors import AppError, Conflict
from assistant.graphs.email import draft_reply
from assistant.graphs.meeting import analyze_meeting
from assistant.graphs.presentation import create_presentation
from assistant.workflows.engine import validate

FLOW = {"name": "kickoff", "steps": [
    {"action": "task.create", "args": {"title": "Kickoff {{inputs.project}}"}},
    {"action": "note.create", "args": {"title": "Notes for {{steps.0.title}}"}},
]}


def test_validate_reports_problems():
    assert validate(FLOW) == []
    errors = validate({"name": "Bad Name", "steps": [{"action": "email.send"}]})
    assert len(errors) == 2


def test_workflow_needs_approval_and_runs(c):
    c.workflows.save(FLOW)
    with pytest.raises(Conflict):
        c.workflows.run("kickoff")
    c.workflows.approve("kickoff")
    run = c.workflows.run("kickoff", {"project": "Beacon"})
    assert run["status"] == "done"
    assert c.notes.all()[0]["title"] == "Notes for Kickoff Beacon"
    c.workflows.save(FLOW)  # an edit needs approval again
    assert not c.workflows.get("kickoff").approved


def test_failed_step_undoes_earlier_steps(c):
    flow = {"name": "broken", "steps": [{"action": "task.create", "args": {"title": "temp"}},
                                        {"action": "event.create", "args": {"title": "no times"}}]}
    c.workflows.save(flow)
    c.workflows.approve("broken")
    run = c.workflows.run("broken")
    assert run["status"] == "failed" and run["steps"][-1]["status"] == "undone"
    assert c.tasks.all() == []


def test_simulate_changes_nothing(c):
    c.workflows.save(FLOW)
    plan = c.workflows.simulate("kickoff", {"project": "X"})
    assert all(step["ok"] for step in plan) and c.tasks.all() == []


def test_meeting_analysis_creates_tasks(c, fake):
    fake.responses.append(json.dumps({"summary": "Planned launch", "decisions": ["Ship in May"],
                                      "action_items": [{"task": "Send deck", "owner": "Ravi", "due": "2026-03-10"},
                                                       {"task": "", "owner": None, "due": None}]}))
    art = analyze_meeting(c, "Ravi: I'll send the deck by the 10th.", create_tasks=True)
    assert len(art["content"]["action_items"]) == 1
    assert c.tasks.all()[0]["title"] == "Send deck"


def test_email_is_only_a_draft(c, fake):
    fake.responses.append('```json\n{"subject": "Re: budget", "body": "Thanks!"}\n```')
    assert draft_reply(c, "Can you confirm the budget?")["content"]["status"] == "draft"


def test_presentation_markdown(c, fake):
    fake.responses.append(json.dumps({"title": "Q2", "slides": [{"title": "Goals", "bullets": ["Grow"]}]}))
    assert "## Goals\n- Grow" in create_presentation(c, "Q2 plan")["content"]["markdown"]


def test_bad_model_json_is_an_error(c, fake):
    fake.responses.append("not json")
    with pytest.raises(AppError):
        draft_reply(c, "hi")
