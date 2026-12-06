import asyncio
import csv
import io
import logging
from contextlib import asynccontextmanager
from datetime import datetime,timedelta,timezone
from collections import Counter
from pathlib import Path
from fastapi import FastAPI,HTTPException,WebSocket,WebSocketDisconnect,UploadFile,File,Request,Body
from typing import Any
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response,FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field
from sqlalchemy import select,delete
from telethon import errors
from .db import *
from .engine import score,SKILLS
from .service import ingest,broadcast,clients
from .telegram import telegram
logging.basicConfig(level=logging.INFO,format="%(message)s")
IST=timezone(timedelta(hours=5,minutes=30))
def ist_date(value):
    return value.replace(tzinfo=timezone.utc).astimezone(IST).date()
STATUSES=["Discovered","Shortlisted","Saved","Applied","Assessment","Interview","Offer Received","Rejected","Withdrawn","Expired"]
@asynccontextmanager
async def lifespan(app):
    seed()
    telegram.task=asyncio.create_task(telegram.worker())
    yield
    await telegram.close()
app=FastAPI(title="InternRadar",lifespan=lifespan)
ORIGINS=["http://localhost:5173","http://127.0.0.1:5173","http://localhost:8000","http://127.0.0.1:8000"]
app.add_middleware(CORSMiddleware,allow_origins=ORIGINS,allow_methods=["GET","POST","PATCH","DELETE"],allow_headers=["Content-Type"])
@app.middleware("http")
async def local_only(request:Request,call_next):
    origin=request.headers.get("origin")
    host=request.headers.get("host","").split(":")[0]
    if host not in ("localhost","127.0.0.1","testserver") or (origin and origin not in ORIGINS): return Response("Local access only",status_code=403)
    if request.method in ("POST","PATCH","DELETE") and request.headers.get("sec-fetch-site")=="cross-site": return Response("Cross-site request rejected",status_code=403)
    return await call_next(request)
class RawPost(BaseModel):
    text:str=Field(min_length=10,max_length=100000)
class UpdateOpportunity(BaseModel):
    status:str|None=None
    saved:bool|None=None
    ignored:bool|None=None
    notes:str|None=Field(default=None,max_length=20000)
    resume_version:str|None=Field(default=None,max_length=300)
    viewed:bool=False
class AuthInput(BaseModel):
    phone:str|None=Field(default=None,max_length=30)
    code:str|None=Field(default=None,max_length=20)
    password:str|None=Field(default=None,max_length=256)
class EventInput(BaseModel):
    title:str=Field(min_length=1,max_length=300)
    kind:str
    starts_at:datetime
    opportunity_id:int|None=None
    notes:str=Field(default="",max_length=10000)
@app.get("/api/health")
def health(): return {"status":"ok","product":"InternRadar"}
@app.get("/api/bootstrap")
async def bootstrap():
    with Session() as db:
        return {"profile":config(db,"profile"),"settings":config(db,"settings"),"profiles":config(db,"profiles",[]),"presets":config(db,"presets",[]),"telegram":await telegram.status(),"statuses":STATUSES}
@app.get("/api/opportunities")
def opportunities(q:str="",status:str="",eligibility:str="",mode:str="",company:str="",location:str="",role:str="",stipend:str="",batch:int=0,source:str="",min_score:int=0,saved:bool=False,recent_days:int=0,deadline:str="",sort:str="recent",page:int=1,limit:int=24):
    with Session() as db:
        rows=list(db.scalars(select(Opportunity).where(Opportunity.ignored==False)))
        def matches(o):
            d=o.details
            return ((not q or q.lower() in (o.company+" "+o.title+" "+o.description).lower())
                and (not status or o.status==status) and (not eligibility or o.eligibility==eligibility)
                and (not mode or d.get("work_mode")==mode) and (not saved or o.saved)
                and o.score>=min_score and company.lower() in o.company.lower() and role.lower() in o.title.lower()
                and location.lower() in (d.get("location") or "").lower()
                and (not batch or batch in d.get("batches",[]))
                and (not stipend or (bool(d.get("stipend")) and "unpaid" not in d["stipend"].lower()))
                and (not recent_days or o.posted_at>=now()-timedelta(days=recent_days))
                and (not deadline or (d.get("deadline") and d["deadline"]<=deadline)))
        rows=[o for o in rows if matches(o)]
        if source:
            ids=set(db.scalars(select(Source.opportunity_id).where(Source.channel_name.contains(source))))
            rows=[o for o in rows if o.id in ids]
        if sort=="viewed": rows=[o for o in rows if o.viewed_at]
        rows.sort(key=lambda o:o.viewed_at if sort=="viewed" else o.score if sort=="score" else (o.details.get("deadline") or "9999") if sort=="deadline" else o.posted_at,reverse=sort!="deadline")
        limit=max(1,min(limit,500))
        return {"total":len(rows),"items":[serialize(o) for o in rows[(max(1,page)-1)*limit:max(1,page)*limit]]}
@app.get("/api/opportunities/{oid}")
def opportunity(oid:int):
    with Session() as db:
        o=db.get(Opportunity,oid)
        if not o: raise HTTPException(404,"Opportunity not found")
        return {**serialize(o),"sources":[serialize(s) for s in db.scalars(select(Source).where(Source.opportunity_id==oid))],"history":[serialize(a) for a in db.scalars(select(Activity).where(Activity.opportunity_id==oid).order_by(Activity.created_at.desc()))]}
@app.post("/api/opportunities")
async def manual(data:RawPost):
    with Session() as db:
        ids,duplicates=ingest(db,data.text,message_id=int(now().timestamp()*1000))
        db.commit()
    await broadcast("opportunities",ids)
    return {"created":ids,"duplicates":duplicates}
@app.patch("/api/opportunities/{oid}")
async def update_opportunity(oid:int,data:UpdateOpportunity):
    with Session() as db:
        o=db.get(Opportunity,oid)
        if not o: raise HTTPException(404,"Opportunity not found")
        if data.status and data.status not in STATUSES: raise HTTPException(422,"Invalid application status")
        duplicate=bool(data.status=="Applied" and o.applied_at)
        if data.status and data.status!=o.status:
            db.add(Activity(opportunity_id=oid,title=o.title+" · "+o.company,old_status=o.status,new_status=data.status))
            if data.status=="Applied" and not o.applied_at: o.applied_at=now()
            o.status=data.status
            if data.status=="Saved": o.saved=True
        for key in ("saved","ignored","notes","resume_version"):
            if getattr(data,key) is not None: setattr(o,key,getattr(data,key))
        if data.viewed: o.viewed_at=now()
        db.commit()
        result=serialize(o)
    await broadcast("refresh")
    return {**result,"duplicate_application_warning":duplicate}
@app.post("/api/opportunities/{oid}/report")
def report(oid:int,data:RawPost):
    with Session() as db:
        if not db.get(Opportunity,oid): raise HTTPException(404,"Opportunity not found")
        db.add(Activity(opportunity_id=oid,title="Extraction correction: "+data.text))
        db.commit()
    return {"message":"Correction recorded locally for manual review"}
@app.get("/api/opportunities/{oid}/draft")
def draft(oid:int,kind:str="email"):
    with Session() as db:
        o,p=db.get(Opportunity,oid),config(db,"profile")
        if not o: raise HTTPException(404,"Opportunity not found")
        skills=", ".join(o.explanation.get("matching_skills",[])[:5]) or ", ".join(p["skills"][:3])
        if kind=="resume":
            text="Emphasize evidence of: "+skills+".\n"+("Consider learning or documenting: "+", ".join(o.explanation.get("missing_skills",[])) if o.explanation.get("missing_skills") else "No additional explicitly requested skills were identified.")+"\nUse quantified project outcomes and only claims you can substantiate."
        elif kind=="dm":
            text=f'Hello, I’m {p["name"]}, a {p["degree"]} student graduating in {p["batch"]}. I’m interested in the {o.title} opening at {o.company}. My background includes {p["experience"]}. Could you share the next steps? Thank you.'
        else:
            text=f'Subject: Application for {o.title}\n\nHello Hiring Team,\n\nI’m {p["name"]}, pursuing {p["degree"]} with a specialization in {p["specialization"]}, graduating in {p["batch"]}. I would like to apply for {o.title} at {o.company}.\n\nMy experience includes {p["experience"]}. My relevant skills include {skills}.\n\nI would welcome the opportunity to discuss my fit. Thank you for your consideration.\n\nBest regards,\n{p["name"]}'
        return {"text":text}
@app.get("/api/dashboard")
def dashboard():
    with Session() as db:
        rows=list(db.scalars(select(Opportunity).where(Opportunity.ignored==False)))
        applications=[o for o in rows if o.applied_at]
        history=list(db.scalars(select(Activity).order_by(Activity.created_at.desc())))
        channels=list(db.scalars(select(Channel)))
        today=datetime.now(IST).date()
        dates=[today-timedelta(days=i) for i in reversed(range(14))]
        counts=Counter(ist_date(o.posted_at) for o in rows)
        applied_counts=Counter(ist_date(o.applied_at) for o in applications)
        responded={a.opportunity_id for a in history if a.new_status in ("Assessment","Interview","Offer Received","Rejected")}
        denominator=len(applications)
        conversion={}
        for label,stages in {"Responded":("Assessment","Interview","Offer Received","Rejected"),"Shortlisted":("Shortlisted",),"Assessment":("Assessment",),"Interview":("Interview",),"Offer":("Offer Received",)}.items():
            ids={a.opportunity_id for a in history if a.new_status in stages}
            numerator=sum(o.id in ids for o in applications)
            conversion[label]={"count":numerator,"rate":round(numerator/denominator*100,1) if denominator else 0}
        response_times=[]
        for o in applications:
            responses=[a.created_at for a in history if a.opportunity_id==o.id and a.new_status in ("Assessment","Interview","Offer Received","Rejected") and a.created_at>=o.applied_at]
            if responses: response_times.append((min(responses)-o.applied_at).total_seconds()/86400)
        stats={"New today":sum(ist_date(o.created_at)==today for o in rows),"Eligible internships":sum(o.eligibility=="Eligible" and o.details.get("employment_type")=="Internship" for o in rows),"High matches":sum(o.score>=75 and o.eligibility!="Not Eligible" for o in rows),"Paid internships":sum(bool(o.details.get("stipend")) and "unpaid" not in o.details["stipend"].lower() and o.details.get("employment_type")=="Internship" for o in rows),"Remote internships":sum(o.details.get("work_mode")=="Remote" and o.details.get("employment_type")=="Internship" for o in rows),"Applications":denominator,"Interviews":conversion["Interview"]["count"],"Offers":conversion["Offer"]["count"]}
        return {"stats":stats,"trend":[{"date":d.strftime("%d %b"),"opportunities":counts[d],"applications":applied_counts[d]} for d in dates],
            "top":[serialize(o) for o in sorted((o for o in rows if o.eligibility!="Not Eligible"),key=lambda o:o.score,reverse=True)[:5]],
            "activity":[serialize(a) for a in history[:12]],"feed":[serialize(o) for o in sorted(rows,key=lambda o:o.created_at,reverse=True)[:6]],
            "events":[serialize(e) for e in db.scalars(select(Event).where(Event.starts_at>=now()).order_by(Event.starts_at).limit(8))],
            "roles":[{"name":k,"value":v} for k,v in Counter(o.details.get("employment_type","Not specified") for o in rows).items()],
            "stipends":[{"name":k,"value":v} for k,v in Counter("Not specified" if not o.details.get("stipend") else "Unpaid" if "unpaid" in o.details["stipend"].lower() else "Paid (amount reported)" for o in rows).items()],
            "conversion":conversion,"denominator":denominator,"pending":sum(o.id not in responded and o.status not in ("Withdrawn","Expired") for o in applications),
            "average_response_days":round(sum(response_times)/len(response_times),1) if response_times else None,
            "duplicates":sum(c.duplicates for c in channels),"processed":sum(c.processed for c in channels),"active_channels":sum(c.enabled for c in channels),
            "last_sync":max((c.last_sync for c in channels if c.last_sync),default=None)}

@app.get("/api/channels")
def channels():
    with Session() as db:
        result=[]
        for c in db.scalars(select(Channel)):
            ids=set(db.scalars(select(Source.opportunity_id).where(Source.channel_id==c.id)))
            opps=[db.get(Opportunity,i) for i in ids]
            useful=sum(o.eligibility in ("Eligible","Possibly Eligible") for o in opps if o)
            result.append({**serialize(c),"opportunities":len(ids),"eligible":useful,"duplicate_percent":round(c.duplicates/max(1,c.processed)*100,1),"relevance_percent":round(useful/max(1,len(ids))*100,1)})
        return sorted(result,key=lambda c:c["eligible"],reverse=True)
@app.patch("/api/channels/{cid}")
def channel_toggle(cid:int,data:dict):
    if not isinstance(data.get("enabled"),bool): raise HTTPException(422,"enabled must be boolean")
    with Session() as db:
        c=db.get(Channel,cid)
        if not c: raise HTTPException(404,"Channel not found")
        c.enabled=data["enabled"]
        db.commit()
    return {"ok":True}
@app.post("/api/channels/discover")
async def discover():
    try:
        await telegram.discover()
        return {"ok":True}
    except errors.FloodWaitError as e: raise HTTPException(429,f"Telegram rate limited. Retry in {e.seconds} seconds.")
    except Exception: raise HTTPException(400,"Could not discover channels. Authenticate Telegram and check your connection.")
@app.post("/api/sync")
async def sync(data:dict={}):
    cid,days=data.get("channel_id"),data.get("days")
    if days is not None:
        if days not in (0,1,7,30) or not cid: raise HTTPException(422,"Select a channel and a valid history range.")
        if telegram.lock.locked(): raise HTTPException(409,"Wait for the active synchronization to finish.")
        with Session() as db:
            c=db.get(Channel,cid)
            if not c or not c.enabled: raise HTTPException(400,"Enable this channel first.")
            c.checkpoint=0
            db.commit()
    return await telegram.sync(cid,days)
@app.post("/api/telegram/auth")
async def authenticate(data:AuthInput):
    async with telegram.auth_lock:
        try:
            c=await telegram.connect()
            if not c: raise HTTPException(400,"Add TELEGRAM_API_ID and TELEGRAM_API_HASH to .env, then restart InternRadar.")
            if data.password: await c.sign_in(password=data.password)
            elif data.code:
                if not telegram.phone or not telegram.phone_hash: raise HTTPException(400,"Request a new code first.")
                await c.sign_in(phone=telegram.phone,code=data.code,phone_code_hash=telegram.phone_hash)
            elif data.phone:
                sent=await c.send_code_request(data.phone)
                telegram.phone,telegram.phone_hash=data.phone,sent.phone_code_hash
                return {"step":"code"}
            else: raise HTTPException(422,"Enter phone number, code, or password.")
            telegram.phone_hash=None
            return {"step":"connected"}
        except errors.SessionPasswordNeededError: return {"step":"password"}
        except errors.FloodWaitError as e: raise HTTPException(429,f"Telegram rate limited authentication. Retry in {e.seconds} seconds.")
        except (errors.PhoneCodeInvalidError,errors.PhoneCodeExpiredError,errors.PasswordHashInvalidError): raise HTTPException(400,"Invalid or expired verification. Retry or request a new code.")
        except HTTPException: raise
        except Exception as e: raise HTTPException(400,"Telegram authentication failed ("+type(e).__name__+"). Check your local configuration.")
@app.post("/api/telegram/logout")
async def logout():
    if telegram.lock.locked(): raise HTTPException(409,"Wait for synchronization to finish.")
    if telegram.client:
        await telegram.client.log_out()
        telegram.client=None
    telegram.phone=telegram.phone_hash=None
    with Session() as db:
        for c in db.scalars(select(Channel)): c.enabled=False
        db.commit()
    return {"ok":True}
def validate_config(key,data):
    if key=="profile":
        if not isinstance(data,dict) or not set(PROFILE).issubset(data): raise HTTPException(422,"Profile fields are missing")
        try:
            if not 2020<=int(data["batch"])<=2060 or not 0<=float(data["cgpa"])<=10: raise ValueError()
            datetime.fromisoformat(data["graduation_date"])
            for k in ("skills","roles","locations"):
                if not isinstance(data[k],list) or not all(isinstance(x,str) for x in data[k]): raise ValueError()
        except (ValueError,TypeError): raise HTTPException(422,"Invalid profile values")
    elif key=="settings":
        if not isinstance(data,dict) or not set(SETTINGS).issubset(data): raise HTTPException(422,"Settings fields are missing")
        try:
            if not 1<=int(data["sync_minutes"])<=1440 or not 0<=int(data["alert_threshold"])<=100: raise ValueError()
            if data["import_days"] not in (0,1,7,30): raise ValueError()
            if not all(0<=int(data[k])<=23 for k in ("quiet_start","quiet_end")): raise ValueError()
            if set(data["weights"])!=set(SETTINGS["weights"]) or not all(0<=float(v)<=100 for v in data["weights"].values()): raise ValueError()
            for k in ("company_blacklist","keyword_blacklist","role_blacklist"):
                if not isinstance(data[k],list) or not all(isinstance(x,str) for x in data[k]): raise ValueError()
        except (ValueError,TypeError,KeyError): raise HTTPException(422,"Invalid settings values")
    elif key in ("profiles","presets"):
        if not isinstance(data,list) or len(data)>100: raise HTTPException(422,"Expected at most 100 entries")
        if key=="profiles":
            for profile in data: validate_config("profile",profile)
@app.get("/api/config/{key}")
def get_config(key:str):
    if key not in ("profile","settings","profiles","presets"): raise HTTPException(404)
    with Session() as db: return config(db,key)
@app.post("/api/config/{key}")
async def set_config(key:str,data:Any=Body(...)):
    if key not in ("profile","settings","profiles","presets"): raise HTTPException(404)
    validate_config(key,data)
    with Session() as db:
        put_config(db,key,data)
        db.flush()
        if key in ("profile","settings"):
            for o in db.scalars(select(Opportunity)):
                o.score,o.eligibility,o.explanation=score(serialize(o),config(db,"profile"),config(db,"settings"),o.posted_at)
        db.commit()
    await broadcast("refresh")
    return {"ok":True}
@app.post("/api/resume")
async def resume(file:UploadFile=File(...)):
    content=await file.read(5*1024*1024+1)
    if len(content)>5*1024*1024: raise HTTPException(413,"Resume must be under 5 MB")
    try:
        if file.filename.lower().endswith(".pdf"):
            from pypdf import PdfReader
            text="\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(content)).pages[:20])
        elif file.filename.lower().endswith(".txt"): text=content.decode("utf-8")
        else: raise ValueError()
    except Exception: raise HTTPException(422,"Upload a readable PDF or UTF-8 text resume.")
    import re
    return {"skills":[s for s in SKILLS if re.search(r"(?<!\w)"+re.escape(s)+r"(?!\w)",text,re.I)],"stored":False}
@app.get("/api/notifications")
def notifications():
    with Session() as db: return [serialize(n) for n in db.scalars(select(Notification).order_by(Notification.created_at.desc()).limit(200))]
@app.patch("/api/notifications/{nid}")
def read_notification(nid:int):
    with Session() as db:
        for n in db.scalars(select(Notification) if nid==0 else select(Notification).where(Notification.id==nid)): n.read=True
        db.commit()
    return {"ok":True}
@app.get("/api/events")
def events():
    with Session() as db: return [serialize(e) for e in db.scalars(select(Event).order_by(Event.starts_at))]
@app.post("/api/events")
async def add_event(data:EventInput):
    if data.kind not in ("Deadline","Interview","Assessment","Follow-up","Start date"): raise HTTPException(422,"Invalid event type")
    with Session() as db:
        if data.opportunity_id and not db.get(Opportunity,data.opportunity_id): raise HTTPException(404,"Opportunity not found")
        values=data.model_dump()
        dt=values["starts_at"]
        if dt.tzinfo: dt=dt.astimezone(timezone.utc).replace(tzinfo=None)
        values["starts_at"]=dt
        e=Event(**values)
        db.add(e)
        db.commit()
        result=serialize(e)
    await broadcast("refresh")
    return result
@app.delete("/api/events/{eid}")
def delete_event(eid:int):
    with Session() as db:
        db.execute(delete(Event).where(Event.id==eid))
        db.commit()
    return {"ok":True}
@app.get("/api/export/{kind}")
def export(kind:str):
    with Session() as db:
        if kind=="settings": return {key:config(db,key) for key in ("profile","settings","profiles","presets")}
        if kind=="ics":
            def esc(t): return t.replace("\\","\\\\").replace("\r","").replace("\n",r"\n").replace(",",r"\,").replace(";",r"\;")
            lines=["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//InternRadar//Local//EN","CALSCALE:GREGORIAN"]
            for e in db.scalars(select(Event)):
                lines+=["BEGIN:VEVENT",f"UID:{e.id}@internradar.local","DTSTAMP:"+now().strftime("%Y%m%dT%H%M%SZ"),"DTSTART:"+e.starts_at.strftime("%Y%m%dT%H%M%SZ"),"SUMMARY:"+esc(e.title),"DESCRIPTION:"+esc(e.notes),"END:VEVENT"]
            lines.append("END:VCALENDAR")
            return Response("\r\n".join(lines)+"\r\n",media_type="text/calendar",headers={"Content-Disposition":'attachment; filename="internradar.ics"'})
        rows=[serialize(o) for o in db.scalars(select(Opportunity))]
        if kind=="json": return rows
        if kind=="csv":
            stream=io.StringIO()
            writer=csv.DictWriter(stream,fieldnames=["id","company","title","score","eligibility","status","url","posted_at"],extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow({k:("'"+str(v) if isinstance(v,str) and v.startswith(("=","+","-","@","\t","\r")) else v) for k,v in row.items()})
            return Response(stream.getvalue(),media_type="text/csv",headers={"Content-Disposition":'attachment; filename="opportunities.csv"'})
        raise HTTPException(404)
@app.post("/api/restore")
async def restore(data:dict):
    for key in ("profile","settings","profiles","presets"):
        if key in data: validate_config(key,data[key])
    with Session() as db:
        for key in ("profile","settings","profiles","presets"):
            if key in data: put_config(db,key,data[key])
        db.flush()
        for o in db.scalars(select(Opportunity)):
            o.score,o.eligibility,o.explanation=score(serialize(o),config(db,"profile"),config(db,"settings"),o.posted_at)
        db.commit()
    return {"ok":True}
@app.delete("/api/data")
async def erase(data:dict):
    if data.get("confirm")!="DELETE": raise HTTPException(400,"Type DELETE to confirm")
    if telegram.lock.locked(): raise HTTPException(409,"Wait for synchronization to finish")
    await logout()
    with Session() as db:
        for table in (Source,Activity,Event,Notification,Opportunity,Channel,Config): db.execute(delete(table))
        db.commit()
    seed()
    await broadcast("refresh")
    return {"ok":True}
@app.websocket("/ws")
async def websocket(ws:WebSocket):
    if ws.headers.get("origin") not in ORIGINS:
        await ws.close(code=1008)
        return
    await ws.accept()
    clients.add(ws)
    try:
        await ws.send_json({"type":"connected"})
        while True: await ws.receive_text()
    except WebSocketDisconnect: pass
    finally: clients.discard(ws)
dist=Path(__file__).resolve().parent.parent/"frontend"/"dist"
if dist.exists():
    app.mount("/assets",StaticFiles(directory=dist/"assets"),name="assets")
    @app.get("/internradar-project-logo.png",include_in_schema=False)
    def project_logo():
        return FileResponse(dist/"internradar-project-logo.png",media_type="image/png")
    @app.get("/{path:path}")
    def frontend(path:str):
        if path.startswith("api/"): raise HTTPException(404)
        return FileResponse(dist/"index.html")

