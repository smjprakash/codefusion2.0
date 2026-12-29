# CodeFusion 2.0 – Stage 1 server-backed edition
KGCAS TECHNICAL TRAINING DEPARTMENT.

## Before deploying
This version contains five **provisional** logical thinking questions, five minutes each (25 minutes maximum), 20 marks per question. SwitchQuest is the first question. The evaluator reviews explanations manually; machine marks use objective answers only. Edit server/contest.cjs and update briefing text after the question count/time is finalized. Do not use the legacy tests as current tests. Stages 2–5 are intentionally NOT open or implemented; qualified students are marked privately for a future release.

## Setup Supabase
1. Create a Supabase project. In SQL Editor execute database/setup.sql once. The attempts table has RLS enabled, no browser read/write grants or policies. Only the backend can use the service role.
2. Obtain the project URL and legacy service_role JWT from project API settings. Do NOT put the key in frontend code or GitHub; never publish the .env file.
3. Generate an independent random password (24+ characters) and session secret (32+ characters). For example, run `node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"` twice and store them securely.

## Deploy on Vercel
1. Upload repository contents, including api/, server/, public/, database/, package.json and vercel.json, to a PRIVATE GitHub repo. Do not publish answer keys in a public repo.
2. Import the repository in Vercel. Framework preset Other; output public; no build command. Set environment variables from .env.example in Vercel's project settings. Use actual values, not placeholders. Do not mark server secrets as public. Deploy.
3. Student URL: https://YOUR-PROJECT.vercel.app/
4. Private evaluator: https://YOUR-PROJECT.vercel.app/admin.html — sign in with the admin password. The URL itself is not secret; the server requires the password. Use a unique random password. Consider Vercel access protection or rate limiting for high-stakes use.
5. Test with a test register number and verify in a student browser that no score is shown. Test a separate unauthenticated browser opening /admin.html and /api/contest?action=admin_list (401). Test in the configured deployment; this package was not connected to a live Supabase instance.

## Administration
The dashboard lists student details, private automatic marks, answers, logs and selected qualifications. Choose qualifiers manually. The shortlist remains private; announce it separately. No student receives marks, answer keys or ranking in any student API response. Server state and scoring are private, requests use an HttpOnly attempt cookie. A register number is unique across devices; losing a cookie requires evaluator assistance. Registration does not prove identity: supervise registration or add authenticated student accounts/roster invitation codes. Closing Stage 1 to new registrations: set STAGE1_OPEN=false and redeploy; active attempts can finish.

Each question has a server-enforced deadline. Submission advances within Stage 1. Expired questions are closed at the server on the next request (including admin listing), including multiple expired questions. After Stage 1, only confirmation is shown; no JSON download. No future-stage questions are available. The browser's tab/paste logs are advisory; they cannot reliably prevent AI use, screenshots or use of another device. For production, review the access rules, test concurrent requests, use a supervised lab, and consider enforced student identities and admin MFA. Admin authentication uses a signed eight-hour HttpOnly cookie, HTTPS-only; no external service account or secrets have been configured in this packaged version. Live deployment and end-to-end browser security tests are pending.

## Tests
Run `npm test` (Node 22), which tests private student projections, stage progression, deadline and one-time entry, and registration validation. This does not validate live database or Vercel configuration.
