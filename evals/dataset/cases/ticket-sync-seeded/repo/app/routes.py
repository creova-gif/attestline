from app.models import TicketDraft
from fastapi import APIRouter

router = APIRouter()


@router.get("/tickets/{ticket_id}", response_model=TicketDraft)
async def get_ticket(ticket_id: str) -> TicketDraft:
    return TicketDraft(title="t", priority=1, assignee="ops")
