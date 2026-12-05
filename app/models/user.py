from datetime import datetime
 
from sqlalchemy import String, func
 
from sqlalchemy.orm import Mapped, mapped_column, relationship
 
from app.database import Base
 
 
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    bio: Mapped[str|None] = mapped_column(String(255))
    
    notes: Mapped[list["Note"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    # Read-only view of the user's notes that are NOT in the trash.
    # `notes` above returns every note (including trashed ones) and is kept for
    # the delete cascade; code that displays notes should use active_notes.
    active_notes: Mapped[list["Note"]] = relationship(
        primaryjoin="and_(User.id == Note.user_id, Note.deleted_at.is_(None))",
        viewonly=True,
    )
 
    tags: Mapped[list["Tag"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
 
    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email}>"