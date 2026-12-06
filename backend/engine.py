"""Conservative deterministic extraction. Missing evidence stays unknown."""
import re
import hashlib
from datetime import datetime, timedelta
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from difflib import SequenceMatcher
from .db import PROFILE, SETTINGS

SKILLS = PROFILE["skills"] + ["Docker", "Kubernetes", "TensorFlow", "PyTorch", "Go", "Rust", "Linux", "Excel"]
URL_RE = re.compile(r'https?://[^\s<>"\]\)]+', re.I)

def safe_url(value):
    if not value or len(value) > 4096 or any(ord(c) < 32 for c in value):
        return None
    try:
        parts = urlsplit(value.strip().rstrip(".,;"))
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
            return None
        if parts.hostname in ("localhost", "0.0.0.0") or parts.hostname.endswith(".local"):
            return None
        import ipaddress
        try:
            if not ipaddress.ip_address(parts.hostname).is_global:
                return None
        except ValueError:
            pass
        return urlunsplit(parts)
    except ValueError:
        return None

def normalize_url(value):
    value = safe_url(value)
    if not value:
        return None
    p = urlsplit(value)
    query = [(k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid")]
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip("/"), urlencode(sorted(query)), ""))

def field(text, names):
    match = re.search(r"(?im)^\s*(?:" + names + r")\s*[:\-–]\s*(.+)$", text)
    return match.group(1).strip() if match else None

def extract(text, urls=None):
    # Explicit separators / repeated Company labels delimit openings; do not guess boundaries.
    parts = re.split(r"\n\s*(?:[-=]{3,}|\*{3,})\s*\n|(?=^Company\s*:)", text, flags=re.M | re.I)
    parts = [p.strip() for p in parts if p.strip()]
    result = []
    for part in parts:
        if not re.search(r"\b(intern\w*|hiring|vacanc\w*|developer|engineer|job|research|recruit\w*|opening)\b", part, re.I):
            continue
        title = field(part, r"role|position|job title|title|opening")
        if not title:
            title = next((x.strip(" •*-#") for x in part.splitlines() if re.search(r"intern|engineer|developer|scientist|research", x, re.I)), "Opportunity")
            title = title[:180]
        company = field(part, r"company|organization|organisation")
        if not company:
            m = re.search(r"(?im)^([\w &.+-]{2,60})\s+(?:is hiring|hiring|careers)\b", part)
            company = m.group(1).strip() if m else "Not specified"
        links = [safe_url(x) for x in URL_RE.findall(part)]
        # External entity links only attach when there is one opening.
        if len(parts) == 1:
            links += [safe_url(x) for x in (urls or [])]
        links = list(dict.fromkeys(x for x in links if x))
        application = next((u for u in links if urlsplit(u).hostname not in ("t.me", "telegram.me")), None)
        batch_lines = "\n".join(x for x in part.splitlines() if re.search(r"batch|graduat|pass.?out|eligible", x, re.I))
        batches = sorted(set(map(int, re.findall(r"\b20[2-4]\d\b", batch_lines))))
        for a, b in re.findall(r"\b(20[2-4]\d)\s*[-–]\s*(20[2-4]\d)\b", batch_lines):
            if 0 <= int(b)-int(a) <= 10:
                batches = sorted(set(batches + list(range(int(a), int(b)+1))))
        stipend = field(part, r"stipend|salary|compensation|pay")
        if not stipend:
            m = re.search(r"(?:₹|INR|Rs\.?|\$)\s*[\d,.]+(?:\s*[kK])?(?:\s*[-–]\s*(?:₹|INR|\$)?\s*[\d,.]+[kK]?)?(?:\s*(?:/|per)\s*(?:month|annum|year|hour))?", part)
            stipend = m.group() if m else ("Unpaid" if re.search(r"\bunpaid\b", part, re.I) else None)
        raw_deadline = field(part, r"deadline|apply by|last date")
        deadline = None
        if raw_deadline:
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %B %Y", "%d %b %Y"):
                try:
                    deadline = datetime.strptime(raw_deadline.strip(), fmt).date().isoformat()
                    break
                except ValueError:
                    pass
        skill_matches = [s for s in SKILLS if re.search(r"(?<!\w)" + re.escape(s) + r"(?!\w)", part, re.I)]
        email = re.search(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", part)
        warnings = []
        if re.search(r"registration fee|security deposit|pay.*(?:fee|training)|payment required|refundable.*deposit", part, re.I):
            warnings.append("Recruitment payment requested. Verify independently before proceeding.")
        for link in links:
            host = urlsplit(link).hostname or ""
            if "xn--" in host or host in ("bit.ly", "tinyurl.com", "shorturl.at") or link.startswith("http:"):
                warnings.append("Unverified or obscured destination: " + host)
        result.append({
            "company": company, "title": title, "description": part, "url": normalize_url(application),
            "fingerprint": hashlib.sha256(re.sub(r"\s+", " ", part.lower()).encode()).hexdigest(),
            "details": {"skills": skill_matches, "batches": batches,
                "education": field(part, r"education|qualification|degree"),
                "experience": field(part, r"experience|exp"),
                "location": field(part, r"location|city"),
                "work_mode": "Remote" if re.search(r"\bremote\b|work from home", part, re.I) else ("Hybrid" if re.search(r"\bhybrid\b", part, re.I) else ("On-site" if re.search(r"on.?site", part, re.I) else None)),
                "stipend": stipend, "duration": field(part, r"duration"), "deadline": deadline,
                "deadline_text": raw_deadline, "email": email.group() if email else None,
                "contact": field(part, r"contact|phone|recruiter"),
                "employment_type": "Internship" if re.search(r"intern", part, re.I) else "Job",
                "links": links, "warnings": warnings}
        })
    return result

def score(item, profile=None, settings=None, posted=None):
    p, settings = profile or PROFILE, settings or SETTINGS
    d = item["details"]
    text = item["description"].lower()
    batch = int(p["batch"])
    batches = d.get("batches", [])
    current_student = bool(re.search(r"third[- ]year|3rd[- ]year|current.*students", text))
    concerns, reasons, ratios = [], [], {}
    eligibility = "Insufficient Information"
    if batches:
        if batch in batches or current_student:
            eligibility = "Possibly Eligible"
            ratios["batch"] = 1
            reasons.append("Graduation batch or current-student requirement matches")
        else:
            eligibility = "Not Eligible"
            ratios["batch"] = 0
            concerns.append("Explicit graduation restriction excludes your batch")
    elif current_student:
        eligibility = "Possibly Eligible"
        ratios["batch"] = .8
    else:
        ratios["batch"] = 0
        concerns.append("Graduation requirements not specified")
    education = (d.get("education") or "").lower()
    ratios["education"] = 0
    if education:
        education_matches = any(w in education for w in ("b.tech", "btech", "b.e", "computer", "engineering", "any degree"))
        ratios["education"] = 1 if education_matches else 0
        if not education_matches:
            concerns.append("Educational requirement requires manual verification")
    cg = re.search(r"(?:minimum|min|at least)\s*(?:cgpa\s*)?(\d(?:\.\d+)?)\s*(?:cgpa|/10)", text)
    if cg and float(cg.group(1)) > float(p["cgpa"]):
        eligibility = "Not Eligible"
        concerns.append("Minimum CGPA exceeds your profile")
    exp = re.search(r"(\d+)\s*\+?\s*(?:years|yrs)", d.get("experience") or "", re.I)
    ratios["experience"] = 0 if exp else (1 if re.search(r"fresher|no experience|0 years", text) else 0)
    if exp and int(exp.group(1)) >= 2:
        eligibility = "Not Eligible"
        concerns.append("Requires at least two years of professional experience")
    if eligibility == "Possibly Eligible" and batches and ratios["education"] and ratios["experience"]:
        eligibility = "Eligible"
    own = {x.lower() for x in p["skills"]}
    matched = [s for s in d.get("skills", []) if s.lower() in own]
    missing = [s for s in d.get("skills", []) if s.lower() not in own]
    ratios["skills"] = len(matched) / max(1, len(d.get("skills", [])))
    ratios["role"] = 1 if any(re.search(r"(?<!\w)" + re.escape(r.lower()) + r"(?!\w)", item["title"].lower()) for r in p["roles"]) else 0
    location = (d.get("location") or "").lower()
    ratios["location"] = 1 if d.get("work_mode") == "Remote" or any(x.lower() in location for x in p["locations"]) else 0
    if re.search(r"(?:us|usa|uk|eu|canadian) (?:citizens|residents) only|must.*(?:us citizen|us citizenship)", text):
        eligibility = "Not Eligible"
        concerns.append("Explicit citizenship or residency restriction")
    ratios["stipend"] = 1 if d.get("stipend") and "unpaid" not in d["stipend"].lower() else 0
    if d.get("stipend") and "unpaid" in d["stipend"].lower() and not p.get("allow_unpaid"):
        concerns.append("Unpaid opportunity is outside your preference")
    age = (datetime.utcnow() - (posted or datetime.utcnow()).replace(tzinfo=None)).days
    ratios["recency"] = max(0, 1 - max(0, age)/30)
    deadline = d.get("deadline")
    ratios["deadline"] = 1 if deadline and deadline >= datetime.utcnow().date().isoformat() else 0
    if deadline and deadline < datetime.utcnow().date().isoformat():
        eligibility = "Not Eligible"
        concerns.append("Application deadline has passed")
    ratios["duration"] = 1 if d.get("duration") else 0
    weights = settings.get("weights", SETTINGS["weights"])
    total = max(1, sum(max(0, float(v)) for v in weights.values()))
    breakdown = {k: round(ratios.get(k, 0)*max(0, float(v))*100/total, 1) for k, v in weights.items()}
    value = min(100, round(sum(breakdown.values())))
    if eligibility == "Not Eligible":
        value = min(value, 49)
    if matched:
        reasons.append("Matching skills: " + ", ".join(matched))
    if ratios["role"]:
        reasons.append("Aligns with your preferred roles")
    return value, eligibility, {"matching_skills": matched, "missing_skills": missing, "reasons": reasons,
        "concerns": concerns, "breakdown": breakdown,
        "category": "Excellent Match" if value >= 90 else "Strong Match" if value >= 75 else "Potential Match" if value >= 50 else "Low Match"}

def is_duplicate(a, b):
    if a["fingerprint"] == b["fingerprint"]:
        return True
    if a.get("url") and a["url"] == b.get("url"):
        # A generic careers link alone is not enough to merge distinct openings.
        return a["title"].lower() == b["title"].lower() and a["company"].lower() == b["company"].lower()
    if a["company"] == "Not specified" or a["company"].lower() != b["company"].lower() or a["title"].lower() != b["title"].lower():
        return False
    if a.get("url") and b.get("url") and a["url"] != b["url"]:
        return False
    return SequenceMatcher(None, a["description"].lower(), b["description"].lower()).ratio() >= .94

