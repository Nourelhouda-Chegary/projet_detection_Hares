# SafeSite AI

Plateforme temps réel de détection des défauts de sécurité sur chantier (non-port de casque, non-port de gilet haute visibilité, intrusion en zone interdite).

> Projet de Master 1 — Systèmes d'Information & Intelligence Artificielle (ESISA).

## Architecture

```mermaid
flowchart LR
    CAM["Flux Vidéo (Fichier / Webcam / RTSP)"] --> INF["services/inference (YOLO11 + ByteTrack + Règles + YuNet)"]
    INF -- "MJPEG protégé (/video_feed/{camera_id})" --> UI["apps/dashboard (React + Vite)"]
    INF -- "Écriture preuves (floutage YuNet)" --> VOL[("storage/incidents (Volume partagé)")]
    INF -- "LPUSH JSON incident" --> RED[("Redis (Liste)")]
    RED -- "BRPOP JSON" --> API["services/api (FastAPI + Auth JWT)"]
    API <--> PG[("PostgreSQL 16")]
    API -- "Fichiers statiques" --> VOL
    API -- "WebSocket JSON" --> UI
    API -- "Alertes" --> TG["Telegram Bot"]
    ML["ml/ (YOLO11n/s/m + ONNX)"] --> MLF["MLflow Tracking"]
```

### Décisions d'architecture clés
- **3 classes YOLO11 uniquement** : `person`, `helmet`, `vest` (l'absence d'EPI est déduite géométriquement dans la logique métier).
- **Flux live MJPEG direct** : servi par `services/inference` (`/video_feed/{camera_id}`) via balise `<img>`, jamais via Redis ni WebSocket.
- **File d'événements Redis simple** : liste `LPUSH`/`BRPOP` transportant uniquement des événements JSON.
- **Preuves visuelles** : volume partagé `./storage/incidents` avec floutage des visages (OpenCV YuNet + repli 25 % supérieurs) appliqué uniquement à l'enregistrement.

## Structure du dépôt

```text
.
├── services/
│   ├── inference/       # Lecture flux, YOLO11, ByteTrack, règles métier, MJPEG, Redis
│   └── api/             # FastAPI, PostgreSQL/Alembic, JWT, WebSocket, Telegram, statiques
├── apps/
│   └── dashboard/       # Frontend React + TypeScript + Tailwind + shadcn/ui
├── ml/                  # Scripts dataset, entraînement YOLO11n/s/m, export ONNX, configs
├── infra/               # Scripts d'init Postgres, Dockerfile MLflow
├── storage/incidents/   # Volume partagé pour images preuves (ignoré par Git)
├── docs/                # Cahier des charges et documentation
├── docker-compose.yml   # Orchestration locale
├── Makefile             # Commandes up, down, test, lint, format
└── .env.example         # Variables d'environnement de référence
```

## Prérequis

- [Docker](https://docs.docker.com/get-docker/) & Docker Compose v2+
- [uv](https://docs.astral.sh/uv/) (Python 3.12)
- `make` (optionnel sous Windows, les commandes `uv` / `docker compose` restent exécutables directement)

## Démarrage rapide (Phase 1)

1. Copier le fichier d'environnement :
   ```bash
   cp .env.example .env
   ```
2. Démarrer l'infrastructure de base (`postgres`, `redis`, `mlflow`) :
   ```bash
   make up
   # ou : docker compose up -d --build
   ```
3. Vérifier l'état des conteneurs (`healthy`) :
   ```bash
   docker compose ps
   ```
   - MLflow UI : http://localhost:5000
   - PostgreSQL : `localhost:5432` (bases `safesite` et `mlflow`)
   - Redis : `localhost:6379`
4. Lancer les tests et vérifications qualité :
   ```bash
   make test
   make lint
   ```
5. Arrêter les conteneurs :
   ```bash
   make down
   ```

## Avancement par phases

- [x] **Phase 1** : Squelette monorepo, Docker Compose (`postgres`, `redis`, `mlflow`), CI GitHub Actions, README
- [ ] **Phase 2** : Pipeline IA en CLI (YOLO11, ByteTrack, règles métier, zones) + tests unitaires
- [ ] **Phase 3** : API FastAPI, PostgreSQL, Alembic, authentification JWT
- [ ] **Phase 4** : Intégration Redis -> API -> WebSocket, MJPEG, floutage YuNet, Telegram
- [ ] **Phase 5** : Dashboard React (flux live, incidents, statistiques, éditeur de zones)
- [ ] **Phase 6** : Dataset, fine-tuning YOLO11n/s/m avec MLflow, export ONNX, benchmark FPS
- [ ] **Phase 7** : Durcissement, tests d'intégration, documentation finale et démo
