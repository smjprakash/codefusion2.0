# CodeFusion 2.0

Flask application for the CodeFusion competition. The existing browser UI remains in `public/`; Flask serves it and provides the `/api/contest` JSON API. Attempt and evaluator data is stored in MySQL.

## Requirements

- Python 3.10 or newer
- MySQL 8.0 or newer

## Local setup

1. Create and activate a virtual environment, then install dependencies:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. In MySQL, run `database/setup.sql`. Create a MySQL user with privileges limited to the `codefusion` database and configure its credentials in `.env`.
3. Copy `.env.example` to `.env`. Set `MYSQL_*`, a unique administrator password of at least 24 characters, and a random session secret of at least 32 characters. For local HTTP development, set `COOKIE_SECURE=false`; keep it `true` when serving over HTTPS.
4. Start the app:

   ```powershell
   waitress-serve --listen=127.0.0.1:5000 app:app
   ```

5. Visit `http://127.0.0.1:5000/`. The private evaluator dashboard is at `http://127.0.0.1:5000/admin.html`.

`STAGE1_OPEN=false` prevents new registrations while allowing existing attempts to continue. `QUESTION_SECONDS` sets the server-enforced duration for each question (default 300 seconds).

## Deployment and security

Run the app behind an HTTPS reverse proxy or a WSGI server. For a trusted reverse proxy other than Vercel that terminates TLS and forwards `X-Forwarded-Proto`, set `TRUST_PROXY=true` so Flask can validate same-origin requests correctly. Set the environment variables in the deployment platform; do not commit `.env`, credentials, or answer keys. Use a dedicated MySQL account with access only to the application database. Back up the database securely.

For Vercel, deploy the repository root with the Flask framework preset (also selected in `vercel.json`), leave the build command and output directory unset, and add the required `MYSQL_*`, `ADMIN_PASSWORD`, and `SESSION_SECRET` environment variables to the deployment. Vercel serves files from `public/` and runs the Flask entrypoint in `app.py`; redeploy after changing the framework preset or environment variables. The MySQL server must be reachable from Vercel.

Student session tokens are stored as hashes in MySQL and delivered in HttpOnly, SameSite cookies. Evaluator access uses a signed, eight-hour HttpOnly cookie. Scores, answer keys, and rankings are not returned to student API requests. Register numbers are unique across attempts; a lost student cookie requires evaluator assistance.

The included five questions and five-minute duration are provisional. The evaluator reviews explanations manually, while automatic marks are based on objective answers. Stages 2–5 are not implemented. Browser activity logs are advisory and cannot reliably prevent use of other devices or screenshots.

## Tests

Run the focused test suite with:

```powershell
python -m unittest discover -s tests
```

The tests cover registration validation, question progression and expiry, private student responses, and unauthenticated API behavior. They do not require a live MySQL server.
