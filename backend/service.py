from datetime import timedelta
from datetime import datetime, timezone
from sqlalchemy import select,or_
from .db import Session, Opportunity, Source, Notification, Event, Activity, config, now, PROFILE, SETTINGS
from .engine import extract, score, is_duplicate
clients = set()
async def broadcast(kind, data=None):
    for ws in list(clients):
        try: await ws.send_json({"type": kind, "data": data})
        except Exception: clients.discard(ws)
def notify(db, key, title, body):
    if not db.scalar(select(Notification).where(Notification.key == key)):
        db.add(Notification(key=key, title=title, body=body))
def ingest(db, text, channel_id=0, channel_name="Manual entry", message_id=0, message_url=None, urls=None, posted=None):
    from .db import serialize
    profile, settings = config(db, "profile", PROFILE), config(db, "settings", SETTINGS)
    created, duplicates = [], 0
    for i, data in enumerate(extract(text, urls)):
        if channel_id and db.scalar(select(Source).where(Source.channel_id == channel_id, Source.message_id == message_id, Source.segment == i)): continue
        if any(w.lower() in data[field].lower() for key,field in [("keyword_blacklist","description"),("company_blacklist","company"),("role_blacklist","title")] for w in settings.get(key,[]) if w): continue
        candidates = db.scalars(select(Opportunity).where(Opportunity.posted_at >= (posted or now())-timedelta(days=30), or_(Opportunity.fingerprint==data["fingerprint"],Opportunity.url==data["url"] if data["url"] else False,Opportunity.company==data["company"]))).all()
        existing = next((o for o in candidates if is_duplicate(data, serialize(o))), None)
        if existing:
            opp = existing
            duplicates += 1
        else:
            value, eligibility, explanation = score(data, profile, settings, posted)
            opp = Opportunity(**data, score=value, eligibility=eligibility, explanation=explanation, posted_at=posted or now())
            db.add(opp)
            db.flush()
            created.append(opp.id)
            if data["details"].get("deadline"):
                from datetime import datetime
                db.add(Event(opportunity_id=opp.id, title=opp.title+" · "+opp.company, kind="Deadline", starts_at=datetime.fromisoformat(data["details"]["deadline"]).replace(hour=23,minute=59)))
            if settings.get("notifications") and value >= settings["alert_threshold"] and eligibility in ("Eligible","Possibly Eligible"):
                notify(db, f"match:{opp.id}", "New match · "+opp.title, f"{opp.company} · {value}% match")
        db.add(Source(opportunity_id=opp.id,channel_id=channel_id,channel_name=channel_name,message_id=message_id,segment=i,message_url=message_url,original=text))
    return created, duplicates
def reminders():
    with Session() as db:
        settings=config(db,"settings",SETTINGS)
        profile=config(db,"profile",PROFILE)
        for o in db.scalars(select(Opportunity)):
            deadline=o.details.get("deadline")
            if deadline and deadline < now().date().isoformat():
                from .db import serialize
                o.score,o.eligibility,o.explanation=score(serialize(o),profile,settings,o.posted_at)
                if o.status in ("Discovered","Shortlisted","Saved"):
                    db.add(Activity(opportunity_id=o.id,title=o.title+" · "+o.company,old_status=o.status,new_status="Expired"))
                    o.status="Expired"
        db.commit()
        if not settings.get("notifications"): return
        for e in db.scalars(select(Event).where(Event.starts_at >= now(),Event.starts_at <= now()+timedelta(days=1))):
            notify(db,f"event:{e.id}",e.kind+" within 24 hours",e.title)
        today=datetime.now(timezone(timedelta(hours=5,minutes=30))).date().isoformat()
        count=len(db.scalars(select(Opportunity).where(Opportunity.created_at >= now()-timedelta(days=1))).all())
        notify(db,"digest:"+today,"Your daily opportunity digest",f"{count} opportunities discovered in the last 24 hours.")
        if now().weekday()==0:
            count=len(db.scalars(select(Activity).where(Activity.new_status=="Applied",Activity.created_at >= now()-timedelta(days=7))).all())
            notify(db,"weekly:"+today,"Your weekly application report",f"{count} applications marked applied in the last 7 days.")
        db.commit()

