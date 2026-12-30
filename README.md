# CodeFusion 2.0

Flask application for the CodeFusion competition. The existing browser UI remains in `public/`; Flask serves it and provides the `/api/contest` JSON API. Attempt and evaluator data is stored in a SQLite database.

## Requirements

- Python 3.10 or newer

## Local setup

1. Create and activate a virtual environment, then install dependencies:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env`. Set a unique administrator password of at least 24 characters and a random session secret of at least 32 characters. For local HTTP development, set `COOKIE_SECURE=false`; keep it `true` when serving over HTTPS.
3. Start the app:

   ```powershell
   python app.py
   ```

4. Visit `http://127.0.0.1:5000/`. The private evaluator dashboard is at `http://127.0.0.1:5000/admin.html`.

The app creates the SQLite database and table on its first database request. By default, the file is `instance/codefusion.sqlite`. Set `SQLITE_DATABASE` to change its location. Back up this file securely.

`STAGE1_OPEN=false` prevents new registrations while allowing existing attempts to continue. `QUESTION_SECONDS` sets the server-enforced duration for each question (default 300 seconds).

## Deployment

Deploy the Flask app to a host that provides a **persistent disk**. Mount the disk and set `SQLITE_DATABASE` to a file path on that disk, for example `/var/data/codefusion.sqlite` if `/var/data` is the host's persistent mount path. Configure `ADMIN_PASSWORD`, `SESSION_SECRET`, and the other environment variables there, and start the app with `python app.py`.

Vercel's function filesystem is temporary and is not suitable for this SQLite database. The app returns an explicit error when it detects a Vercel runtime rather than silently storing competition data on temporary disk. To stay on Vercel, use an external persistent database instead.

For a trusted reverse proxy other than Vercel that terminates TLS and forwards `X-Forwarded-Proto`, set `TRUST_PROXY=true` so Flask can validate same-origin requests correctly. Never commit `.env`, credentials, or the database file.

Student session tokens are stored as hashes in SQLite and delivered in HttpOnly, SameSite cookies. Evaluator access uses a signed, eight-hour HttpOnly cookie. Scores, answer keys, and rankings are not returned to student API requests. Register numbers are unique across attempts; a lost student cookie requires evaluator assistance.

SQLite serializes writes, so it is suitable for a small competition but not high write volume. For larger events, use a managed database designed for concurrent access.

The included five questions and five-minute duration are provisional. The evaluator reviews explanations manually, while automatic marks are based on objective answers. Stages 2–5 are not implemented. Browser activity logs are advisory and cannot reliably prevent use of other devices or screenshots.

## Tests

Run the focused test suite with:

```powershell
python -m unittest discover -s tests
```

The tests cover registration validation, question progression and expiry, private student responses, the Flask frontend route, and unauthenticated API behavior. They do not require an external database.
