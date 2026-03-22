# Job Explorer

Small Flask app that searches Swedish job ads via the public [JobTech search API](https://jobsearch.api.jobtechdev.se/), shows results in a table, and charts jobs by city. Optional email summary from the chart page (SendGrid or SMTP).

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # optional: add secrets locally
```

Edit `data/email_addresses.py` with real addresses if you use chart emails.

## Run

From the project root (`job-explorer/`):

```bash
flask --app app run --debug
```

Open http://127.0.0.1:5000 — Home, Jobs, and Chart pages.

## Tests

```bash
pytest tests/ -v
```

Tests stub the JobTech client so they do not call the live API.

## Environment

See `.env.example`. Email is optional: without SendGrid or SMTP, the chart “Email this summary” action runs in demo mode (no send, friendly message).
