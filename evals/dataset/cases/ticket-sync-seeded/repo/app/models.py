from pydantic import BaseModel


class TicketDraft(BaseModel):
    title: str
    priority: int
    assignee: str
