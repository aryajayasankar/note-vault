from sqlalchemy import String, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.note_tags import note_tags

class Tag(Base):
    __tablename__ = "tags"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_tags_user_name"),)
    
 
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    
    user: Mapped["User"]=relationship(back_populates="tags")
    notes: Mapped[list["Note"]] = relationship(
        secondary=note_tags, back_populates="tags"
    )

    # Read-only view of this tag's notes that are NOT in the trash.
    # `notes` above returns trashed notes too, because relationships don't use
    # the filters in note_service.
    active_notes: Mapped[list["Note"]] = relationship(
        secondary=note_tags,
        primaryjoin="Tag.id == note_tags.c.tag_id",
        secondaryjoin="and_(Note.id == note_tags.c.note_id, Note.deleted_at.is_(None))",
        viewonly=True,
    )
 
    def __repr__(self) -> str:
        return f"<Tag id={self.id} title={self.name!r}>"