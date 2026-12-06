"""All postings below are SYNTHETIC TEST FIXTURES, never real vacancies."""
import copy
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from fastapi.testclient import TestClient
from sqlalchemy import select
from backend.db import *
from backend.engine import extract,score,safe_url,normalize_url,is_duplicate
from backend.service import ingest
from backend.main import app
from backend.telegram import TelegramService
FIXTURE="""Company: SYNTHETIC TEST COMPANY
Role: Software Engineering Intern
Eligibility: 2028 graduates
Education: B.Tech Computer Science
Experience: Fresher
Skills: Python, React, SQL, Docker
Location: India
Work mode: Remote
Stipend: INR 25000/month
Duration: 3 months
Deadline: 2030-01-01
Apply: https://example.com/jobs/intern-001?utm_source=test
"""
def test_parse_fields():
    o=extract(FIXTURE)[0]
    assert o["company"]=="SYNTHETIC TEST COMPANY"
    assert o["details"]["batches"]==[2028]
    assert o["details"]["skills"]==["Python","SQL","React","Docker"]
    assert o["url"]=="https://example.com/jobs/intern-001"
    assert o["details"]["deadline"]=="2030-01-01"
def test_missing_not_hallucinated():
    o=extract("Hiring software engineering interns. Send a resume.")[0]
    assert o["company"]=="Not specified"
    assert o["details"]["stipend"] is None
    assert score(o)[1]=="Insufficient Information"
def test_non_job_rejected():
    assert extract("Hello everyone, have a lovely weekend!")==[]
def test_multiple_openings():
    items=extract(FIXTURE+"\n---\n"+FIXTURE.replace("Software Engineering","Machine Learning").replace("intern-001","intern-002"))
    assert len(items)==2
    assert items[0]["url"]!=items[1]["url"]
def test_repeated_company_boundary():
    assert len(extract(FIXTURE+"\n"+FIXTURE.replace("intern-001","intern-002")))==2
def test_eligibility_explicit_restriction():
    o=extract(FIXTURE.replace("2028 graduates","2025, 2026, 2027 graduates"))[0]
    value,status,explanation=score(o)
    assert status=="Not Eligible" and value<50
    assert explanation["concerns"]
def test_student_exception():
    o=extract(FIXTURE.replace("2028 graduates","2027 graduates or third-year students"))[0]
    assert score(o)[1]!="Not Eligible"
def test_eligible_and_explainable():
    value,status,explanation=score(extract(FIXTURE)[0])
    assert status=="Eligible" and 75<=value<=100
    assert "Docker" in explanation["missing_skills"]
    assert "Python" in explanation["matching_skills"]
    assert abs(value-sum(explanation["breakdown"].values()))<=1
def test_expired_and_experience():
    assert score(extract(FIXTURE.replace("2030-01-01","2020-01-01"))[0])[1]=="Not Eligible"
    assert score(extract(FIXTURE.replace("Experience: Fresher","Experience: 3+ years"))[0])[1]=="Not Eligible"
def test_cgpa():
    assert score(extract(FIXTURE+"\nMinimum 8.5 CGPA")[0])[1]=="Not Eligible"
def test_url_validation():
    for u in ["javascript:alert(1)","file:///etc/passwd","https://user:password@example.com","http://127.0.0.1/x","http://192.168.1.1","https://localhost/x","https://[::1]/","https://example.com/\nhi"]:
        assert safe_url(u) is None
    assert normalize_url("https://EXAMPLE.com/a/?utm_source=t&id=1#hash")=="https://example.com/a?id=1"
def test_suspicious_post():
    o=extract(FIXTURE+"\nRegistration fee required: INR 500\nhttps://bit.ly/example")[0]
    assert len(o["details"]["warnings"])==2
def test_duplicate_rules():
    a=extract(FIXTURE)[0]
    b=extract(FIXTURE.replace("utm_source=test","utm_source=other"))[0]
    assert is_duplicate(a,b)
    b["title"]="Different Role"
    b["fingerprint"]="different"
    assert not is_duplicate(a,b)
    b=extract(FIXTURE.replace("intern-001","intern-002"))[0]
    assert not is_duplicate(a,b)
def test_dedupe_preserves_sources_and_replay():
    with Session() as db:
        ids,dup=ingest(db,FIXTURE,-1001,"SYNTHETIC CHANNEL",1)
        assert len(ids)==1 and dup==0
        db.commit()
        ids,dup=ingest(db,FIXTURE,-1002,"SYNTHETIC SECOND CHANNEL",2)
        assert ids==[] and dup==1
        db.commit()
        ingest(db,FIXTURE,-1002,"SYNTHETIC SECOND CHANNEL",2)
        db.commit()
    with Session() as db:
        assert len(db.scalars(select(Opportunity)).all())==1
        assert len(db.scalars(select(Source)).all())==2
def test_api_persistence_and_status():
    with TestClient(app) as client:
        assert client.get("/api/health").json()["status"]=="ok"
        oid=client.post("/api/opportunities",json={"text":FIXTURE}).json()["created"][0]
        assert client.patch(f"/api/opportunities/{oid}",json={"status":"Applied","notes":"SYNTHETIC NOTE"}).status_code==200
        assert client.patch(f"/api/opportunities/{oid}",json={"status":"Invalid"}).status_code==422
        assert client.patch(f"/api/opportunities/{oid}",json={"status":"Applied"}).json()["duplicate_application_warning"]
        client.patch(f"/api/opportunities/{oid}",json={"status":"Interview"})
        d=client.get("/api/dashboard").json()
        assert d["stats"]["Applications"]==1 and d["conversion"]["Interview"]["rate"]==100
        assert client.get(f"/api/opportunities/{oid}").json()["notes"]=="SYNTHETIC NOTE"
        assert client.get("/api/opportunities?min_score=90").status_code==200
    with Session() as db:
        assert db.get(Opportunity,oid).status=="Interview"
        assert len(db.scalars(select(Activity)).all())==2
def test_empty_dashboard_no_fabricated_data():
    with TestClient(app) as client:
        assert all(v==0 for v in client.get("/api/dashboard").json()["stats"].values())
        assert client.get("/api/opportunities").json()["items"]==[]
def test_security_and_config():
    with TestClient(app) as client:
        assert client.post("/api/opportunities",headers={"Origin":"https://evil.example"},json={"text":FIXTURE}).status_code==403
        assert client.post("/api/config/settings",json={"sync_minutes":0}).status_code==422
        boot=client.get("/api/bootstrap").json()
        assert "api_hash" not in str(boot).lower()
        assert client.request("DELETE","/api/data",json={"confirm":"NO"}).status_code==400
def test_calendar_exports_and_notifications():
    with TestClient(app) as client:
        r=client.post("/api/events",json={"title":"SYNTHETIC interview","kind":"Interview","starts_at":"2030-01-02T10:00:00+05:30","notes":"Synthetic, test; only"})
        assert r.status_code==200
        ics=client.get("/api/export/ics").text
        assert "20300102T043000Z" in ics and "Synthetic\\, test\\; only" in ics
        assert client.get("/api/export/csv").status_code==200
        assert client.get("/api/export/settings").status_code==200
        assert client.patch("/api/notifications/0").status_code==200
def test_websocket_and_origin():
    with TestClient(app) as client:
        with client.websocket_connect("/ws",headers={"Origin":"http://127.0.0.1:8000"}) as ws:
            assert ws.receive_json()["type"]=="connected"
            client.post("/api/opportunities",json={"text":FIXTURE})
            assert ws.receive_json()["type"]=="opportunities"
async def test_checkpoint_atomic_and_recovery():
    with Session() as db:
        db.add(Channel(id=-1001,name="SYNTHETIC CHANNEL",enabled=True))
        db.commit()
        channel=db.get(Channel,-1001)
    service=TelegramService()
    def msg(i):
        return SimpleNamespace(id=i,message=FIXTURE.replace("intern-001",f"intern-{i}"),date=now(),buttons=[],get_entities_text=lambda:[])
    await service.process(channel,msg(10))
    # A restart replays the last message safely, then advances to the missed one.
    restarted=TelegramService()
    await restarted.process(channel,msg(10))
    await restarted.process(channel,msg(11))
    with Session() as db:
        assert db.get(Channel,-1001).checkpoint==11
        assert db.get(Channel,-1001).processed==2
        assert len(db.scalars(select(Opportunity)).all())==2
async def test_disabled_channel_not_ingested():
    with Session() as db:
        db.add(Channel(id=-1001,name="SYNTHETIC disabled",enabled=False))
        db.commit()
        channel=db.get(Channel,-1001)
    m=SimpleNamespace(id=1,message=FIXTURE,date=now(),buttons=[],get_entities_text=lambda:[])
    await TelegramService().process(channel,m)
    with Session() as db: assert not db.scalars(select(Opportunity)).all()



def test_valid_settings_profile_and_presets():
    with TestClient(app) as client:
        boot=client.get("/api/bootstrap").json()
        settings={**boot["settings"],"onboarded":True}
        result=client.post("/api/config/settings",json=settings)
        assert result.status_code==200, result.text
        assert client.get("/api/bootstrap").json()["settings"]["onboarded"] is True
        assert client.post("/api/config/profile",json=boot["profile"]).status_code==200
        assert client.post("/api/config/profiles",json=[boot["profile"]]).status_code==200
        assert client.post("/api/config/presets",json=[{"name":"SYNTHETIC","filters":{"mode":"Remote"}}]).status_code==200
