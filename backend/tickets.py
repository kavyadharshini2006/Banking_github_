import uuid
from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.models import Ticket


def create_ticket(db: Session, user_id: int, ticket_data):
    try:
        data = (
            ticket_data.model_dump()
            if hasattr(ticket_data, "model_dump")
            else ticket_data.dict()
        )

        new_ticket = Ticket(
            ticket_id="TKT-" + uuid.uuid4().hex[:8].upper(),
            user_id=user_id,
            **data
        )

        db.add(new_ticket)
        db.commit()
        db.refresh(new_ticket)
        return new_ticket

    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Unable to create ticket: {str(e)}"
        )


def get_user_tickets(db: Session, user_id: int):
    return db.query(Ticket).filter(
        Ticket.user_id == user_id
    ).all()


def get_ticket_by_id(db: Session, ticket_id: str):
    ticket = db.query(Ticket).filter(
        Ticket.ticket_id == ticket_id
    ).first()

    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    return ticket