# InternRadar
Discover faster. Apply smarter.

A local Windows internship workspace built with React, Vite, TypeScript, Tailwind, accessible Radix/shadcn-style components, Framer Motion, Recharts, FastAPI, SQLAlchemy, SQLite, Alembic and Telethon. The design uses monochrome surfaces and teal accents. 

## Quick start (Windows)
Install Python 3.11+ and Node.js 20.19+. Clone this repository, run setup.bat, then edit the generated .env file with your own TELEGRAM_API_ID and TELEGRAM_API_HASH from https://my.telegram.org/apps. Run start.bat after saving your credentials.

1. Double-click **start.bat**.
2. Open **http://127.0.0.1:8000** if the browser does not open automatically.
3. In **Settings → Telegram connection**, enter your phone number with country code.
4. Enter Telegram's verification code and, if requested, your two-factor password.
5. In **Telegram Channels**, discover your joined groups/channels and explicitly enable job-related sources.
6. Import 24 hours, 7 days, 30 days, or all accessible history per channel.
7. Review your candidate profile and matching weights.

Your API credentials are saved in the ignored local .env file. They are never returned to the frontend. Live Telegram authentication and ingestion cannot be verified until you finish the phone/code flow and select channels.

Double-click **stop.bat** to stop the process created by start.bat. The launcher verifies its recorded executable, PID and creation time before stopping it; it never kills all Python processes.

## Fresh setup
Install Python 3.11+ and Node.js 20.19+ (Node 22/24 also supported), then run:
~~~bat
setup.bat
start.bat
~~~
Setup creates .venv, installs requirements and the frontend lockfile, builds the UI, and runs Alembic migrations. It preserves an existing .env.

## Development
From this project folder, in two terminals:
~~~powershell
.\.venv\Scripts\python.exe -m backend.init_db
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
~~~
~~~powershell
cd frontend
npm run dev
~~~
Open http://127.0.0.1:5173. In normal use the production build is served directly by FastAPI on port 8000, so only one background process is necessary.

## Implemented
- Real Telethon phone/OTP/2FA authentication, persistent local sessions, group/channel discovery, opt-in monitoring, ordered checkpoint recovery, periodic polling, live new-message triggers, retry and FloodWait handling.
- Text, embedded entity and URL-button extraction. No attachments downloaded. Private conversations are never ingested, and the application never sends messages through your personal account.
- Deterministic structured parsing, original-message preservation, explicit multi-opening boundaries, normalized URLs and conservative deduplication with all sources retained.
- Explainable weighted matching, matching/missing skills, batch restrictions, minimum CGPA and professional-experience checks, expired deadlines, citizenship restriction checks, and visible unknown eligibility.
- Dashboard, searchable discovery grid/list/table, filters, pagination, saved searches, bookmarks, full detail drawers, source links, manual posting import and extraction reports.
- Kanban and table tracking across ten stages, accessible status selectors, notes, resume-version tracking, applied dates, status history and duplicate-application warnings.
- Calendar month/week/agenda views, interview/assessment/follow-up/start events, extracted deadlines and ICS export.
- Real analytics, history-based conversion metrics, daily digest, weekly report, in-app reminders, notification history/read state and opt-in desktop alerts with quiet hours.
- Candidate profile editing, multiple profile snapshots, local PDF/TXT resume skill extraction, personalized email/DM drafts and resume suggestions. Drafts are never sent automatically.
- Blacklists, settings backup/restore, CSV/JSON export, local data deletion and Telegram logout.
- Light/dark/system themes, responsive desktop/tablet/mobile layouts, keyboard command palette, WebSocket updates and reconnection, empty/error/loading states.
- Local-only binding, origin/host checks, escaped React text, external URL validation, spreadsheet formula escaping, ignored credentials/session files and migrations.

## Structure
~~~text
backend/
  db.py           SQLAlchemy schema, local configuration and candidate defaults
  engine.py       Deterministic extraction, matching, URL checks and deduplication
  service.py      Ingestion transactions, notifications and event reminders
  telegram.py     Telethon authentication/session and checkpoint synchronization
  main.py         Local REST API, WebSocket endpoint and built frontend
  init_db.py      Alembic initialization
frontend/
  src/App.tsx             App shell, onboarding and real-time updates
  src/Dashboard.tsx       Overview and analytics
  src/Opportunities.tsx   Discovery, details and tracker
  src/Pages.tsx           Channels, calendar, profile, settings and notifications
  src/ui.tsx              Accessible shared components
  src/lib.ts              Typed API models
  src/styles.css          Teal light/dark responsive design
migrations/       Alembic schema revisions
tests/            Isolated, explicitly synthetic test fixtures
scripts/          Windows lifecycle scripts and isolated QA server
data/             Private SQLite database and Telegram session (gitignored)
.runtime/         Launcher process record and logs (gitignored)
~~~

## Testing
~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
npm --prefix frontend run build
~~~
Tests create a temporary database and explicitly disable Telegram credentials. They never modify the real feed or contact Telegram.

For isolated manual browser QA, run:
~~~powershell
.\.venv\Scripts\python.exe -m scripts.qa_server
~~~
In a separate terminal:
~~~powershell
cd frontend
npm run dev -- --mode qa
~~~
This serves a separate temporary database on port 8001 through the frontend at 5173. All synthetic test postings must clearly say SYNTHETIC TEST. Do not confuse the QA preview with your real application at port 8000.

## Metrics and extraction rules
- All counts come from SQLite. No seed vacancies or fabricated trends.
- Submitted applications are opportunities with an applied_at timestamp.
- Response/assessment/interview/offer conversion uses all submitted applications as denominator and counts historical stage transitions. Rejected is a response, not pending.
- Pending means no recorded response and not withdrawn/expired. First response time is measured from application time to the earliest response transition.
- User-facing dates and times are displayed in India Standard Time (IST, UTC+05:30). Internal timestamps remain UTC for reliable synchronization. Calendar event inputs use the browser's local time and are stored/exported in UTC. A date-only application deadline is interpreted as 23:59 UTC; verify the source's timezone.
- Missing evidence earns no score points. Explicit incompatible graduation requirements cap the score below 50. No batch requirement produces Insufficient Information unless current-student eligibility is explicitly stated.
- Eligible requires explicit matching batch, education and fresher evidence; Possibly Eligible still needs manual verification.
- Duplicate matching uses message hashes, normalized URLs plus company/role identity, and very high text similarity within 30 days. Different application URLs are not fuzzy-merged.
- Explicit separators and repeated Company labels split multiple openings. Unstructured roundups can require manual separation.
- “Paid” means a stipend/salary was reported and not labeled unpaid. Amounts and payment claims are not independently verified.
- Reminder and digest generation runs with the synchronization worker. Desktop pop-ups require the dashboard to be open and permission granted. Quiet hours suppress pop-ups, not stored in-app history.

## Known limitations
- Telegram login and a successful real synchronization remain manual verification steps.
- This is a deterministic parser, not a universal natural-language extractor. Unusual message formats, relative dates, ambiguous eligibility, hidden links in multi-opening roundups and compensation periods may require source review. Extraction reports are stored locally for review; they do not auto-correct rules.
- Company logos are not guessed; monograms are used. No remote image fetches are needed.
- Role analytics currently distinguishes internships from jobs. Stipend analytics shows paid/unpaid/unspecified availability, not currency-normalized amounts.
- The tracker fetches opportunities in batches of 500. Discovery is paginated; very large local datasets may need additional performance tuning.
- Optional Ollama extraction, Telegram bot alerts, native system tray and Windows startup registration are not implemented. Background monitoring works while the local server runs.
- No automated applications, recruiter messages, or attachment downloads.
- The production launcher serves the compiled React frontend from FastAPI instead of running an additional Node development server.
- Telegram session files and .env contain sensitive local authentication material. Keep the project on your own Windows account and avoid sharing data/ or .env.
- stop.bat terminates the recorded Windows process. Foreground Ctrl+C uses FastAPI's shutdown hook to disconnect Telethon gracefully.

## Data and recovery
The SQLite database and Telegram session live in data/. Keep this folder private. Copy it only while the server is stopped if you need a complete local backup. Settings export excludes API credentials and session files. Deleting application data resets the profile/settings to defaults and logs Telegram out, but intentionally leaves .env unchanged.

If a sync hits a Telegram rate limit, the UI reports the waiting period; the next eligible sync resumes from the committed checkpoint. Do not repeatedly request verification codes. If the server fails to launch, inspect .runtime/server-error.log.


