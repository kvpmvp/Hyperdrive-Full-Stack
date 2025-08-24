from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import String, Integer, DateTime, Text, Float, Boolean
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from datetime import datetime
import os

class Base(DeclarativeBase):
    pass

class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    creator: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    goal_algo: Mapped[float] = mapped_column(Float, nullable=False)  # human ALGO (e.g. 10.0)
    token_pool: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # total tokens seeded
    rate_per_algo: Mapped[int] = mapped_column(Integer, nullable=False, default=0) # tokens per ALGO

    description: Mapped[str] = mapped_column(Text, default="")
    problem: Mapped[str] = mapped_column(Text, default="")
    solution: Mapped[str] = mapped_column(Text, default="")
    business_model: Mapped[str] = mapped_column(Text, default="")
    investment_ask: Mapped[str] = mapped_column(Text, default="")
    incentive_pool: Mapped[str] = mapped_column(Text, default="")
    contact_email: Mapped[str] = mapped_column(String(200), default="")
    project_link: Mapped[str] = mapped_column(String(512), default="")

    # On-chain metadata
    app_id: Mapped[int] = mapped_column(Integer, default=0)     # Algorand Application ID
    asa_id: Mapped[int] = mapped_column(Integer, default=0)     # ASA for rewards
    deadline_rounds: Mapped[int] = mapped_column(Integer, default=0)
    funded: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

def get_engine():
    db_url = os.environ.get("DATABASE_URL", "sqlite:///hyperdrive.db")
    return create_engine(db_url, echo=False, future=True)

def get_session_factory():
    engine = get_engine()
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)
