# Suma — Su dinero, simplemente sumado.

Plain-language money tracking for self-employed households. Rigorous
double-entry accounting under the hood; four numbers on the surface:
**Entró · Salió · Le queda · Guarde para impuestos.**

Bilingual (EN/ES) from day one. AI receipt & voice capture with a confidence
gate — it never silently guesses on your money. One-click Schedule C export
your tax preparer can actually use.

## Quick start

```bash
cd backend
pip install -r requirements.txt
cp ../.env.example .env
alembic upgrade head
uvicorn app.main:app --reload
# open http://localhost:8000  — API docs at /docs
python -m pytest
```

`ANTHROPIC_API_KEY` is optional — without it, capture falls back to a
pre-filled manual review sheet.

## Stack

FastAPI · SQLAlchemy 2 · SQLite→Postgres · vanilla-JS PWA (no build step) ·
Claude (Sonnet) for extraction.

See **CLAUDE.md** for architecture, invariants, and the roadmap.

## Private beta access

English is the default for new accounts. Choose English or Español before requesting an invitation link. The email and password screen use that choice. The signed-in language switch saves the preference across devices.

Use SQLite 3.35+ and a single HTTPS origin. Set BETA_EMAILS to the approved
comma-separated addresses. Configure PUBLIC_URL with the canonical HTTPS
origin and the SMTP_HOST, SMTP_PORT (implicit TLS), SMTP_USER, SMTP_PASSWORD
and MAIL_FROM variables in the private runtime. Never commit credentials.
Keep proxy request bodies and authorization cookies out of logs. Configure
trusted proxy addresses carefully for client IP throttling.

Invited users enter their email and choose the invitation button. New accounts
and password resets use the same single-use 15-minute email challenge. Changing
a password invalidates existing sessions. The invitation list controls new
registrations only. Existing accounts retain access. Legacy books have no
login and require a separately reviewed ownership migration.

Test delivery with an authorized mailbox before onboarding. Mail is sent as
a background task without a durable retry queue. Unconfigured mail logs a
generic failure and cannot complete registration. Review the audit blockers
before accepting any real financial data.

## AI cost control

EXTRACTION_DAILY_LIMIT defaults to 0. A positive allowance and configured
provider are both required for external extraction. Every attempted call,
including timeouts, reserves a slot per user and UTC day. Photos, voice
transcripts and typed notes share the same allowance. When unavailable,
captures still enter manual review. This limits provider requests only.
Set separate storage limits and monitor actual provider usage before beta.
