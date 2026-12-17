"""Which function runs each job kind. A handler gets (container, payload) and returns a JSON result."""

from datetime import date


def _index(c, p):
    return c.indexer.index(p["workspace"], p.get("folder", ""))


def _meeting(c, p):
    from assistant.graphs.meeting import analyze_meeting

    return analyze_meeting(c, p["transcript"], p.get("title", "Meeting"))


def _email(c, p):
    from assistant.graphs.email import draft_reply

    return draft_reply(c, p["email"], p.get("instructions", ""))


def _presentation(c, p):
    from assistant.graphs.presentation import create_presentation

    return create_presentation(c, p["topic"], p.get("slides", 5), p.get("notes", ""))


def _workflow(c, p):
    return c.workflows.run(p["workflow"], p.get("inputs", {}))


def _briefing(c, p):
    from assistant.services.briefing import briefing

    return briefing(c.calendar, c.tasks, date.fromisoformat(p["day"]), c.settings.timezone)


HANDLERS = {
    "knowledge.index": _index,
    "meeting.analyze": _meeting,
    "email.draft": _email,
    "presentation.create": _presentation,
    "workflow.run": _workflow,
    "briefing": _briefing,
}
