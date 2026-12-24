# Phase 09 — GitHub Integration

## Webhook receiver
- Endpoint: `POST /webhooks/github`.
- Requires `GITHUB_WEBHOOK_SECRET` in the hosting environment.
- Verifies the `X-Hub-Signature-256` HMAC SHA-256 signature against the exact raw request body.
- Requires a delivery ID and event name.
- Stores only delivery ID, event name, action, SHA-256 payload digest and receipt time.
- Does not store raw webhook bodies, tokens or secrets.
- Duplicate delivery IDs are acknowledged without creating a second event.
- Invalid signatures are rejected. Missing webhook configuration returns HTTP 503.
- Verified events are recorded only; the endpoint does not run code, merge pull requests, deploy services or invoke AI.

## Admin setup
1. Create a high-entropy webhook secret in a trusted password manager.
2. Add it as `GITHUB_WEBHOOK_SECRET` in the hosting provider's environment settings.
3. Configure the GitHub webhook to use HTTPS and the same secret.
4. Subscribe only to the event types the project needs.
5. Send a test delivery and confirm the receiver records it.
6. Rotate the secret if it may have been exposed; update both sides together.

Never paste the secret into chat, source code, issue comments or logs.

## Operational notes
- Keep webhook request size limits enabled.
- Review webhook receipt records and failed deliveries through the hosting/GitHub dashboards.
- Treat webhook content as untrusted input. Future event processors must use explicit allowlists and separate authorization checks.
- Webhook delivery is not authorization to change repository code or production state.
