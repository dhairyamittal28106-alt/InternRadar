import os
from pathlib import Path
from datetime import datetime, timezone
from sqlalchemy import create_engine, String, Text, Integer, DateTime, Boolean, ForeignKey, JSON, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from dotenv import load_dotenv

load_dotenv()
DATA = Path(os.getenv("INTERNRADAR_DATA_DIR", "./data")).resolve()
DATA.mkdir(parents=True, exist_ok=True)
engine = create_engine("sqlite:///" + str(DATA / "internradar.db"), connect_args={"check_same_thread": False})
Session = sessionmaker(engine, expire_on_commit=False)

def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

class Base(DeclarativeBase):
    pass

class Config(Base):
    __tablename__ = "config"
    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)

class Channel(Base):
    __tablename__ = "channels"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    username: Mapped[str | None] = mapped_column(String, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    checkpoint: Mapped[int] = mapped_column(Integer, default=0)
    processed: Mapped[int] = mapped_column(Integer, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, default=0)
    last_sync: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

class Opportunity(Base):
    __tablename__ = "opportunities"
    id: Mapped[int] = mapped_column(primary_key=True)
    company: Mapped[str] = mapped_column(String, default="Not specified", index=True)
    title: Mapped[str] = mapped_column(String, index=True)
    description: Mapped[str] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    fingerprint: Mapped[str] = mapped_column(String, index=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    score: Mapped[int] = mapped_column(Integer, default=0, index=True)
    eligibility: Mapped[str] = mapped_column(String, default="Insufficient Information", index=True)
    explanation: Mapped[dict] = mapped_column(JSON, default=dict)
    posted_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    status: Mapped[str] = mapped_column(String, default="Discovered", index=True)
    saved: Mapped[bool] = mapped_column(Boolean, default=False)
    ignored: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    resume_version: Mapped[str] = mapped_column(String, default="")
    applied_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    viewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

class Source(Base):
    __tablename__ = "sources"
    __table_args__ = (UniqueConstraint("channel_id", "message_id", "segment", name="uq_source_message_segment"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id"), index=True)
    channel_id: Mapped[int] = mapped_column(Integer, index=True)
    message_id: Mapped[int] = mapped_column(Integer)
    segment: Mapped[int] = mapped_column(Integer, default=0)
    channel_name: Mapped[str] = mapped_column(String)
    message_url: Mapped[str | None] = mapped_column(String, nullable=True)
    original: Mapped[str] = mapped_column(Text)

class Activity(Base):
    __tablename__ = "activity"
    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String)
    old_status: Mapped[str | None] = mapped_column(String, nullable=True)
    new_status: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String, unique=True)
    title: Mapped[str] = mapped_column(String)
    body: Mapped[str] = mapped_column(Text)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    starts_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    notes: Mapped[str] = mapped_column(Text, default="")

PROFILE = {
    "name": "Dhairya Mittal", "degree": "B.Tech Computer Science and Engineering",
    "specialization": "AI and Machine Learning", "year": "Third year",
    "batch": 2028, "cgpa": 7.99, "country": "India", "graduation_date": "2028-05-01",
    "experience": "AI and Cybersecurity internship at C-DAC", "dsa": "400+ LeetCode problems",
    "skills": ["Python", "Java", "C++", "SQL", "JavaScript", "TypeScript", "React", "Next.js",
        "FastAPI", "Node.js", "PostgreSQL", "Redis", "Machine Learning", "Artificial Intelligence",
        "REST APIs", "Git", "AWS", "Cloud Computing"],
    "roles": ["Software", "SDE", "AI", "Machine Learning", "Data Science", "Generative AI",
        "LLM", "Backend", "Full Stack", "Cloud", "DevOps", "MLOps", "Research", "Summer", "Winter"],
    "locations": ["India", "Remote"], "allow_unpaid": False,
}
SETTINGS = {
    "sync_minutes": 15, "import_days": 7, "alert_threshold": 75, "quiet_start": 22, "quiet_end": 8,
    "notifications": True, "desktop_notifications": False, "company_blacklist": [],
    "keyword_blacklist": [], "role_blacklist": [], "onboarded": False,
    "weights": {"batch": 25, "education": 10, "skills": 20, "role": 15, "experience": 5,
                "location": 8, "stipend": 5, "recency": 5, "deadline": 5, "duration": 2},
}

def config(db, key, default=None):
    row = db.get(Config, key)
    return row.value if row else default

def put_config(db, key, value):
    row = db.get(Config, key)
    if row:
        row.value = value
    else:
        db.add(Config(key=key, value=value))

def seed():
    with Session() as db:
        for key, value in [("profile", PROFILE), ("settings", SETTINGS), ("profiles", []), ("presets", [])]:
            if not db.get(Config, key):
                put_config(db, key, value)
        db.commit()

def serialize(obj):
    return {c.name: (getattr(obj, c.name).isoformat() + "Z" if isinstance(getattr(obj, c.name), datetime)
                     else getattr(obj, c.name)) for c in obj.__table__.columns}

