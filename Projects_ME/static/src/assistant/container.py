"""Builds every service once and wires them together. Everything else gets the container."""

from assistant.agents.approvals import ApprovalService
from assistant.agents.base import AgentRunner
from assistant.agents.conversations import ConversationStore
from assistant.agents.registry import AgentRegistry
from assistant.config.settings import Settings, load_settings
from assistant.database.engine import Database
from assistant.jobs.queue import JobQueue
from assistant.knowledge.indexer import Indexer
from assistant.knowledge.retrieval import Retriever
from assistant.llm.gateway import LLMGateway
from assistant.memory.profile import MemoryService, ProfileStore
from assistant.safety.audit import Audit
from assistant.services.calendar import CalendarService
from assistant.services.files import FileService
from assistant.services.notes import NoteService
from assistant.services.tasks import TaskService
from assistant.workflows.engine import WorkflowService


class Container:
    def __init__(self, settings: Settings | None = None, llm_provider=None):
        self.settings = s = settings or load_settings()
        self.db = Database(s.db_path)
        self.db.create_all()
        self.audit = Audit(self.db)

        self.tasks = TaskService(self.db, self.audit)
        self.calendar = CalendarService(self.db, self.audit, s.timezone)
        self.notes = NoteService(self.db, self.audit)
        self.files = FileService(s.workspaces, self.audit)
        self.profile = ProfileStore(s.data_dir / "profile.json")
        self.memory = MemoryService(self.db)
        self.indexer = Indexer(self.db, s.workspaces)
        self.retriever = Retriever(self.db)
        self.jobs = JobQueue(self.db)

        self.llm = LLMGateway(s, self.db, llm_provider)
        self.agents = AgentRegistry()
        self.conversations = ConversationStore(self.db)
        self.approvals = ApprovalService(self.db, self.audit)
        self.runner = AgentRunner(self)
        self.workflows = WorkflowService(self)
