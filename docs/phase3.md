# Phase 3 — Limites connues et décisions de sécurité

- **URLs signées & Anti-path-traversal** : Les images preuves sont servies via des URLs signées courte durée (`GET /incidents/{id}/image-url`, TTL configurable 60–300 s, 180 s par défaut). Les tests couvrent l'expiration du jeton (`401`) et les tentatives de path traversal même avec jeton valide (`is_relative_to`, bloqué `403`/`404`).
- **Visibilité de `/docs` et `/metrics`** : `/docs` (Swagger UI) et `/metrics` (compteurs JSON simples : uptime, requêtes, erreurs, validations/rejets) sont **publics** par défaut en environnement de développement/soutenance. En production, ils doivent être restreints par reverse-proxy ou désactivés (`docs_url=None`).
- **Rate limiter de login** : `LoginRateLimiter` est stocké **en mémoire** (fenêtre glissante par `IP + email`). Cette limite est acceptable pour une instance API unique ; en déploiement multi-workers ou multi-conteneurs, il faudrait le déplacer vers Redis.
