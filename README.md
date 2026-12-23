# MATHAI DEVCORE — Phase 02

Cloud admin foundation for the MATHAI project. This phase includes:
- Admin login using a password hash stored in environment variables
- Mobile-friendly dashboard
- Task submission and PostgreSQL persistence
- Task history and audit log
- Health endpoint for Render

**Phase 02 (branch: phase-02-ai-engine):** Admin can request one OpenAI implementation plan and one independent Gemini review for each task. Results are stored for review. This phase does not execute generated code, edit repository files, create branches, open pull requests, or deploy automatically. Task submission alone remains queued.

## Phase 02 AI settings

Set these optional Render environment variables to select model IDs:
- `AI_ENABLED` (default: `false`; set to `true` only after an adult account owner has approved API spending)
- `OPENAI_MODEL` (set to a model ID supported by the OpenAI API account)
- `GEMINI_MODEL` (set to a model ID supported by the Gemini API account)
- `AI_DAILY_TASK_LIMIT` (default: 3; hard-capped at 5)

AI calls are blocked unless `AI_ENABLED=true`. When enabled, the Admin action calls both providers once per task. A task is never automatically retried, and the daily limit bounds usage. API calls can incur charges. Keep keys only in Render Environment Variables; never commit them to GitHub. The output is advisory and must be reviewed by a human.

## Deploy to Render from Android

1. Download and unzip this project.
2. Open GitHub in Chrome and create a **new private repository**, e.g. `mathai-devcore`.
3. Upload the contents of this folder to that repository (not the parent folder).
4. Open Render in Chrome and sign in.
5. Choose **New + → Blueprint** and connect the new repository.
6. Render reads `render.yaml`. Review the web service and PostgreSQL database, then deploy.
7. In the service's **Environment** page, add:
   - `ADMIN_USERNAME`: choose a username
   - `ADMIN_PASSWORD_HASH`: paste the generated Werkzeug password hash
8. Save changes and wait for deployment. Open the service URL and sign in.
9. Check `https://YOUR-SERVICE.onrender.com/health`; expected response is `{"status":"ok","database":"connected",...}`.

## Generate an Admin password hash

Install Werkzeug locally (`pip install werkzeug`), then run `python generate_admin_hash.py`. It asks for the password without displaying it and prints the hash. Copy only the hash into Render. On Android, this can be run in Pydroid 3 after installing Werkzeug. Do not paste the password into ChatGPT, GitHub, or source code.

Alternative command on a trusted computer:

```bash
python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('YOUR-STRONG-PASSWORD'))"
```

On Android, use a trusted local Python environment with Flask/Werkzeug installed, or generate the hash in a temporary local Python environment. Do not paste your password into ChatGPT, GitHub, or source code. Do not use an online hash generator for a real admin password.

## Local run

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export SECRET_KEY="a-long-random-secret"
export ADMIN_USERNAME="admin"
export ADMIN_PASSWORD_HASH="your-generated-hash"
export COOKIE_SECURE="false"
python app.py
```

Open `http://127.0.0.1:5000`.

## Security notes

- Keep the repository private.
- Never commit `.env`, API keys, passwords, database URLs, or deploy hooks.
- Use a unique, long admin password and enable MFA on GitHub/Render.
- Phase 02 supports AI planning and review only; generated code is never executed and GitHub is not written by the AI pipeline.
- Keep deployment approval manual. Review every proposed change before merging.
- Render's free web services may sleep when idle; continuous availability generally requires an eligible paid service plan. Database pricing and availability are separate.
