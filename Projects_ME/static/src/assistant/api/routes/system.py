from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import text

from assistant import __version__
from assistant.api.deps import get_c
from assistant.services.briefing import briefing as make_briefing
from assistant.tools.catalog import catalog

router = APIRouter(tags=["system"])


@router.get("/health")
def health(c=Depends(get_c)):
    """Public. Never shows secrets, only whether a key is set."""
    with c.db.session() as s:
        s.execute(text("SELECT 1"))
    return {"status": "ok", "version": __version__, "llm_key_configured": bool(c.settings.anthropic_api_key)}


@router.get("/briefing")
def briefing(day: date | None = None, c=Depends(get_c)):
    return make_briefing(c.calendar, c.tasks, day or date.today(), c.settings.timezone)


@router.get("/audit")
def audit(limit: int = 100, c=Depends(get_c)):
    return c.audit.recent(limit)


@router.get("/llm/usage")
def llm_usage(c=Depends(get_c)):
    return c.llm.usage()


@router.get("/tools")
def tools(c=Depends(get_c)):
    return catalog(c.agents)
