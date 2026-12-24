# MATHAI DEVCORE — Phase 10 Release Candidate

Cloud admin foundation for the MATHAI project. This phase includes:
- Admin login using a password hash stored in environment variables
- Mobile-friendly dashboard
- Task submission and PostgreSQL persistence
- Task history and audit log
- Health endpoint for Render

**Phase 02–03 proposal pipeline (branch: phase-02-ai-engine):** Admin can request an OpenAI implementation plan and Gemini review, or request a bounded code proposal. The proposal pipeline reads a small set of existing source files, asks OpenAI for complete-file replacements, asks Gemini for a static review, then creates a separate branch and a **draft** Pull Request only when the review begins with APPROVE. It never executes generated code, merges a PR, or deploys. Admin must inspect the diff and run tests manually.

## Phase 02 AI settings

Set these optional Render environment variables to select model IDs:
- `AI_ENABLED` (default: `false`; set to `true` only after an adult account owner has approved API spending)
- `OPENAI_MODEL` (set to a model ID supported by the OpenAI API account)
- `GEMINI_MODEL` (set to a model ID supported by the Gemini API account)
- `AI_DAILY_TASK_LIMIT` (default: 3; hard-capped at 5)

AI calls are blocked unless `AI_ENABLED=true`. API calls can incur charges; an adult account owner must approve spending first. Keep keys only in Render Environment Variables; never commit them to GitHub. The proposal action is limited to one attempt per task and the configured daily limit. Failed attempts are not retried automatically. The patch is limited to 3 existing `.py`, `.html`, `.css`, or `.js` files (24,000 characters each); tests, migrations, hidden files, dependencies, workflows, and deployment settings are excluded. Gemini performs a static review only; no tests are claimed to have run. A human must inspect the draft PR and test it before merging. The repository includes `tests/test_app.py`; GitHub Actions runs `python -m unittest discover -s tests -v` as part of Phase 02 CI.

## Additional Render variables for the proposal pipeline

Only configure these after the account owner has approved API spending:
- `AI_ENABLED`: keep `false` until approved; then set to `true` to enable AI actions.
- `OPENAI_API_KEY` and `OPENAI_MODEL`: API key and a model ID enabled for the OpenAI API account.
- `GEMINI_API_KEY` and `GEMINI_MODEL`: API key and a model ID enabled for the Google AI account.
- `GITHUB_TOKEN`: fine-grained GitHub token for this repository with **Contents: Read and write** and **Pull requests: Read and write**. Never put this token in source code or send it in chat.
- `GITHUB_REPOSITORY`: `thanhthongbt0504-jpg/mathai-devcore`.
- `GITHUB_BASE_BRANCH`: `main` (must match the repository default branch).

Keep `AI_ENABLED=false` if any key, model ID, permission, or budget is not ready. The repository remains unchanged until an Admin requests a proposal. The system creates a draft PR; it does not merge it.

## Deploy to Render from Android

An existing Render service and GitHub repository are already configured for this project. Do not create a replacement repository or service for routine Phase 02 updates. The Phase 01–10 work is proposed through ordered Draft Pull Requests. Review each diff and the dependency chain before any integration into `main`. After an approved merge, confirm the Render deployment and check `/health` before treating the release as live.

## Generate an Admin password hash

Install Werkzeug locally (`pip install werkzeug`), then run `python generate_admin_hash.py`. It asks for the password without displaying it and prints the hash. Copy only the hash into Render. On Android, this can be run in Pydroid 3 after installing Werkzeug. Do not paste the password into ChatGPT, GitHub, or source code.

Alternative command on a trusted computer:

```bash
python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('YOUR-STRONG-PASSWORD'))"
```

On Android, use a trusted local Python environment with Flask/Werkzeug installed, or generate the hash in a temporary local Python environment. Do not paste your password into ChatGPT, GitHub, or source code. Do not use an online hash generator for a real admin password.

## Database mode and deployment safety

- Non-development environments require DATABASE_URL. The application fails closed rather than silently creating a local SQLite database when this variable is missing.
- Local development may use SQLite only when APP_ENV=development is explicitly set.
- Render must keep its PostgreSQL connection string in the service Environment settings; never commit or share the value.
- Production startup no longer calls `db.create_all()`. The schema is managed by Flask-Migrate/Alembic. See `migrations/README.md` before running any migration against an existing database.

## Local run

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export SECRET_KEY="a-long-random-secret"
export ADMIN_USERNAME="admin"
export ADMIN_PASSWORD_HASH="your-generated-hash"
export COOKIE_SECURE="false"
export APP_ENV="development"
flask --app app db upgrade
python app.py
```

Open `http://127.0.0.1:5000`.

## Security notes

- This repository is currently public by the project owner's choice; assume all committed source and documentation are publicly visible.
- Never commit `.env`, API keys, passwords, database URLs, or deploy hooks. Store secrets only in Render Environment Variables.
- Use a unique, long admin password and enable MFA on GitHub/Render.
- Phase 02 can propose code changes on a separate branch and open a draft Pull Request after review. Generated code is never executed, merged, or deployed automatically.
- Keep deployment approval manual. Review every proposed change before merging.
- Render's free web services may sleep when idle; continuous availability generally requires an eligible paid service plan. Database pricing and availability are separate.
