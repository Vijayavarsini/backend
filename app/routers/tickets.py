from fastapi import APIRouter, Depends, HTTPException
from bson import ObjectId
from datetime import datetime
from pydantic import BaseModel
from typing import Optional, List

from motor.motor_asyncio import AsyncIOMotorDatabase
from app.dependencies import get_db, get_current_user

router = APIRouter(prefix="/tickets", tags=["Tickets"])

# ------------------------------
# 🧩 MODELS
# ------------------------------
class Comment(BaseModel):
    text: str
    is_public: bool = True
    created_at: Optional[datetime] = None
    author_id: Optional[str] = None

class UpdateTicketModel(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None

# ------------------------------
# 🧭 PATCH — Update Ticket
# ------------------------------
@router.patch("/{ticket_id}")
async def update_ticket(
    ticket_id: str,
    update: UpdateTicketModel,
    db: AsyncIOMotorDatabase = Depends(get_db),
    user: dict = Depends(get_current_user)
):
    ticket = await db["tickets"].find_one({"_id": ObjectId(ticket_id)})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    if "status" in update.dict(exclude_unset=True):
        allowed_statuses = ["open", "in_progress", "closed"]
        if update.status not in allowed_statuses:
            raise HTTPException(status_code=400, detail="Invalid status")

    update_data = {k: v for k, v in update.dict().items() if v is not None}
    if update_data:
        update_data["updated_at"] = datetime.utcnow()
        await db["tickets"].update_one({"_id": ObjectId(ticket_id)}, {"$set": update_data})

        await db["audit_logs"].insert_one({
            "ticket_id": ticket_id,
            "action": "update",
            "user": user["email"],
            "changes": update_data,
            "timestamp": datetime.utcnow()
        })

    return {"message": "Ticket updated successfully"}

# ------------------------------
# 💬 POST — Add Comment
# ------------------------------
@router.post("/{ticket_id}/comment")
async def add_comment(
    ticket_id: str,
    comment: Comment,
    db: AsyncIOMotorDatabase = Depends(get_db),
    user: dict = Depends(get_current_user)
):
    ticket = await db["tickets"].find_one({"_id": ObjectId(ticket_id)})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    comment.created_at = datetime.utcnow()
    comment.author_id = str(user["_id"])
    comment.is_public = True  # force public

    await db["tickets"].update_one(
        {"_id": ObjectId(ticket_id)},
        {"$push": {"comments": comment.dict()}}
    )

    await db["audit_logs"].insert_one({
        "ticket_id": ticket_id,
        "action": "comment_added",
        "user": user["email"],
        "comment": comment.text,
        "timestamp": datetime.utcnow()
    })

    return {"message": "Comment added successfully"}

# ------------------------------
# 📖 GET — View Comments
# ------------------------------
@router.get("/{ticket_id}/comments", response_model=List[Comment])
async def get_comments(
    ticket_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db)
):
    ticket = await db["tickets"].find_one({"_id": ObjectId(ticket_id)})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    comments = ticket.get("comments", [])
    return comments

# ------------------------------
# ✏️ PATCH — Update Comment
# ------------------------------
class UpdateCommentModel(BaseModel):
    text: Optional[str] = None
    is_public: Optional[bool] = None

@router.patch("/{ticket_id}/comments/{comment_index}")
async def update_comment(
    ticket_id: str,
    comment_index: int,
    update: UpdateCommentModel,
    db: AsyncIOMotorDatabase = Depends(get_db),
    user: dict = Depends(get_current_user)
):
    ticket = await db["tickets"].find_one({"_id": ObjectId(ticket_id)})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    comments = ticket.get("comments", [])
    if comment_index < 0 or comment_index >= len(comments):
        raise HTTPException(status_code=404, detail="Comment not found")

    if update.text:
        comments[comment_index]["text"] = update.text
    if update.is_public is not None:
        comments[comment_index]["is_public"] = update.is_public
    comments[comment_index]["updated_at"] = datetime.utcnow()

    await db["tickets"].update_one(
        {"_id": ObjectId(ticket_id)},
        {"$set": {"comments": comments}}
    )

    await db["audit_logs"].insert_one({
        "ticket_id": ticket_id,
        "action": "comment_updated",
        "user": user["email"],
        "comment_index": comment_index,
        "updates": update.dict(exclude_unset=True),
        "timestamp": datetime.utcnow()
    })

    return {"message": "Comment updated successfully"}
