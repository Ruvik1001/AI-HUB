# Bring-your-own providers and nodes

Users can attach OpenAI-compatible endpoints: public cloud, LAN (`http://192.168.x.x:port`), or a self-hosted server.

- Records live in `user_providers`. API keys are Fernet-encrypted in `secret_blob`.
- Responses expose a key fingerprint only.
- LAN / loopback / HTTP require `allow_lan=true` (explicit consent).
- Cloud metadata addresses (`169.254.169.254` and equivalents) stay blocked.
- Chat can set `user_provider_id` to route that turn to the user endpoint.
- Paired Local Runtime nodes are listed via `GET /api/v1/devices/mine` and can be revoked.

Hub-wide operator keys in `secrets.env` remain the default chain when the user does not pick a personal provider.
