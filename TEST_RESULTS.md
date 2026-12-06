# Verification report

Verified on 6 December 2026 in D:\Desktop\Intern Radar.

## Automated checks
- Python test suite: **22 passed** (13.18 seconds on the final run).
- One third-party deprecation warning: Starlette recommends httpx2 for future TestClient versions. No application test failed.
- TypeScript type-check and Vite production build: **passed**.
- Production JavaScript bundles split into application, motion and charts; all below Vite's default 500 KB warning threshold.
- Python compileall: **passed**.
- Alembic schema: **0001 (head)**.
- npm dependency audit at install: **0 vulnerabilities reported**.
- Source scan: **no Sparkles icons or purple/violet palette values remain**.
- Actual production HTTP checks: /, health, bootstrap, dashboard, opportunities, channels, events and notifications all **200**.
- Built CSS/JavaScript asset URLs all **200**.
- Real application feed: **0 opportunities** before Telegram authentication. Synthetic fixtures did not enter the real database.

## Test coverage
Deterministic extraction; missing information; non-job rejection; multiple openings; explicit graduation restrictions and third-year exception; explainable scoring; expired deadlines; experience and CGPA restrictions; invalid/internal/suspicious URLs; deduplication and source preservation; replay idempotency; persistence; application status/history; duplicate application warnings; analytics denominators; empty data; host/origin restrictions; settings/profile/preset request bodies; calendar timezone conversion and ICS escaping; exports; notification state; WebSocket delivery; checkpoint restart recovery; disabled-channel exclusion.

## Browser checks and limits
- Initial desktop dashboard inspected in light and dark themes.
- Desktop at 1440px and tablet at 768px had no document-level horizontal overflow.
- Live workspace updates connected.
- Updated production DOM confirmed teal accent #0f766e and zero sparkle icons.
- Browser testing uncovered an onboarding save request-body error; fixed and covered by a passing regression test.
- Subsequent browser access to the isolated QA preview was declined. Final mobile interactions, drag/drop, and the corrected onboarding UI were **not fully browser-verified**.
- Final screenshots were not saved. Earlier screenshots show the superseded palette and should not be used as final product imagery.

## Telegram verification
API credentials are configured locally. A network connection to Telegram was established, but the account has **not been authenticated**. Actual channel discovery and ingestion are **not verified** until phone/OTP/2FA login and explicit channel selection complete.

## Remaining optional integrations
Ollama extraction, Telegram bot notifications, native tray integration and automatic Windows startup registration are not implemented. See README.md for extraction and analytics limitations.



## Incremental update
- Attached InternRadar wordmark and mark added to the frontend and favicon.
- User-facing timestamps and dashboard date buckets now display in IST (UTC+05:30); internal storage and ICS export remain UTC.
