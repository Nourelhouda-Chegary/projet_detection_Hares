# Phase 4a — Intégration `inference -> Redis -> API -> PostgreSQL -> WebSocket`

## 1. Chaîne de traitement & Redimensionnement 720p

- **Récupération de la configuration** : au démarrage, `services/inference` appelle `GET /internal/cameras-config` (protégé par `X-Internal-Token`) pour obtenir les caméras actives et leurs zones polygonales normalisées `[0.0, 1.0]`.
- **Sources supportées** : flux RTSP, webcam (`0`, `1`, ...), et fichier vidéo lu **en boucle à vitesse réelle** (pour la démo), avec reconnexion automatique (backoff exponentiel).
- **Redimensionnement 720p avant inférence** : pour les clips 4K (trop lents sur CPU), chaque frame est redimensionnée à `1280×720` max via `resize_to_max_720p` (`cv2.INTER_AREA`, ratio conservé) **avant** l'inférence YOLO11 et la conversion des zones normalisées en pixels.

## 2. File Redis fiable (`BLMOVE`) & Idempotence

- L'inférence publie par `LPUSH` dans `safesite:incidents` :
  - des événements `incident` (`event_id` UUID, `occurred_at` UTC, `video_timestamp_s`, `model_name`, `model_version`, `image_path` relatif, `bbox`),
  - des lots de compteurs `counter_batch` (`batch_id` UUID, `camera_id`, `bucket_hour` UTC, `persons_observed`, `persons_in_violation`).
- Le worker de l'API utilise `BLMOVE` vers `safesite:incidents:processing`, reprend les messages `:processing` au démarrage après crash, applique `ON CONFLICT (event_id) DO NOTHING` (incidents) et `applied_counter_batches` (compteurs), puis retire de `:processing` (`LREM`). Les messages invalides sont déplacés vers `safesite:incidents:dead-letter` (taille exposée dans `GET /metrics`).
- Un incident n'est poussé sur le WebSocket (`/ws/alerts?token=...`, ticket court issu de `POST /ws/ticket`) **que si l'insertion a réellement créé une ligne**.

## 3. Taux de conformité (`camera_counters`)

$$\text{Taux de conformité} = 1 - \frac{\text{persons\_in\_violation}}{\text{persons\_observed}}$$

- `persons_observed` : nombre de personnes **distinctes** (`(run_id, track_id)`) observées par caméra et par heure UTC (`run_id` UUID généré à chaque exécution de l'inférence).
- `persons_in_violation` : nombre de personnes **distinctes** ayant déclenché au moins un incident confirmé sur le même bucket horaire.

## 4. Floutage des visages & Conservation (Loi 09-08)

- **Floutage à l'écriture uniquement** : `FaceBlurrer` utilise OpenCV YuNet (`face_detection_yunet_2023mar.onnx`, licence **MIT**, SHA-256 vérifié) sur l'image preuve, avec repli sur les **25 % supérieurs** de chaque boîte `person` si aucun visage n'est détecté.
- **Durée de conservation limitée (Loi 09-08)** : la purge automatique (`purge_old_evidence`) supprime au démarrage de l'API les images preuves plus anciennes que `RETENTION_DAYS` (30 jours par défaut, paramétrable).
