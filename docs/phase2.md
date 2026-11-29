# Phase 2 — Pipeline IA en CLI & Logique métier

## 1. Modèles provisoires évalués (Hugging Face)

| Dépôt Hugging Face | Architecture | Licence déclarée & remarque légale | `model.names` lus dans `.pt` | Classes inattendues / ignorées |
| --- | --- | --- | --- | --- |
| `melihuzunoglu/ppe-detection` | Ultralytics YOLO11 (`best.pt`) | **AGPL-3.0** | `0: helmet`, `1: human`, `2: no-helmet`, `3: vest` | `no-helmet` (classe négative ignorée), `human` mappé vers `person` |
| `Hansung-Cho/yolov8-ppe-detection` | Ultralytics YOLOv8n (`best.pt`) | **MIT affichée** sur le dépôt, mais **base Ultralytics YOLOv8 en AGPL-3.0** | `0: Hardhat`, `1: Mask`, `2: NO-Hardhat`, `3: NO-Mask`, `4: NO-Safety Vest`, `5: Person`, `6: Safety Cone`, `7: Safety Vest`, `8: machinery`, `9: vehicle` | `Mask`, `NO-Hardhat`, `NO-Mask`, `NO-Safety Vest`, `Safety Cone`, `machinery`, `vehicle` (ignorées) |

> Conformément à la décision d'architecture #1, seules les 3 classes canoniques `person`, `helmet` et `vest` sont transmises au domaine métier via [mapping_melihuzunoglu_ppe.json](file:///c:/Users/pc/Desktop/projet_detection_Hares/ml/configs/mapping_melihuzunoglu_ppe.json) et [mapping_hansung_yolov8_ppe.json](file:///c:/Users/pc/Desktop/projet_detection_Hares/ml/configs/mapping_hansung_yolov8_ppe.json).

## 2. Vérifications qualité dans Docker (`safesite-inference:phase2`, Python 3.12.8)

- `pytest -v` : **17 passed in 14.07s** (`test_config.py`, `test_tracker.py` avec `frame_skip=1` et `5`, `test_incident_engine.py`, `test_ppe_association.py` incluant `test_top_clipped_person_skips_helmet_evaluation`, `test_zones.py`, `test_smoke.py`).
- `mypy` (`domain/`) : **Success: no issues found in 6 source files**.
- `ruff check .` & `ruff format --check .` : **All checks passed! / 19 files already formatted**.

## 3. Évaluation par clip contre la vérité terrain (CPU Docker, `frame_skip=5`)

*Conditions : comparaisons portant sur **12 clips** issus de banques d'images avec une **vérité terrain établie à l'œil** (`S1_1.mp4` exécuté avec `--min-duration 1`, les 11 autres clips avec `--min-duration 3.0`). Les **FPS CPU mesurés (0,4 à 5,8 FPS)** sont **en dessous de l'objectif de 5 à 8 FPS pour les clips 4K** (3840×2160).*

### 3.1 Modèle `melihuzunoglu/ppe-detection` (YOLO11)

| Clip | Résolution / FPS | FPS mesurés | Attendues | Levées (TP) | Manquées (FN) | Fausses alertes (FP) | Observations |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `S1.mp4` | 1280×720 @ 29.97 | 1.98 | 2 | 2 | 0 | 0 | `no_helmet` + `no_vest` à 3.003 s |
| `S1_1.mp4` (`--min-duration 1`) | 3840×2160 @ 25.00 | 0.53 | 2* | 2 | 0 | 0 | `track_id=2` (0.6 s → 1.6 s) ; `track_id=4` visible 0.8 s (< 1 s) |
| `S1_2.mp4` | 3840×2160 @ 29.97 | 2.01 | 2 | 2 | 0 | 0 | Casquette non confondue avec un casque (`helmet=0`) |
| `S1_3.mp4` | 3840×2160 @ 29.97 | 2.01 | 10 | 7 | 3 | 0 | `helmet=99` : certaines casquettes prises pour des casques |
| `s2.mp4` | 768×432 @ 50.00 | 4.73 | 1 | 1 | 0 | 3 | Re-tracking `id=1,2,4` (`no_vest`) + 1 faux `no_helmet` (`id=4`) |
| `S2_1.mp4` | 768×432 @ 24.00 | 1.65 | 3 | 2 | 1 | 1 | Tablier gris pris pour un gilet (`vest=118`) + 1 faux `no_helmet` (`id=1`) |
| `S3.mp4` | 1920×1080 @ 29.97 | 1.86 | 7 | 7 | 0 | 0 | 7/7 `no_helmet`, 0 `no_vest` |
| `S4.mp4` | 3840×2160 @ 50.00 | 2.25 | 0 | 0 | 0 | 0 | Aucune fausse alerte |
| `S4_1.mp4` | 3840×2160 @ 50.00 | 2.25 | 0 | 0 | 0 | 3 | Ouvriers de dos : `no_vest` (`id=1`), `no_helmet` (`id=1,2`) |
| `S4_2.mp4` | 3840×2160 @ 25.00 | 1.98 | 0 | 0 | 0 | 0 | Aucune fausse alerte |
| `S4_3.mp4` | 1920×1080 @ 25.00 | 3.15 | 0 | 0 | 0 | 1 | 1 faux `no_vest` (`id=2`) en gros plan |
| `S5.mp4` | 3840×2160 @ 50.00 | 2.15 | 1 | 1 | 0 | 0 | 1 `no_vest` (`id=2` gauche) à 3.0 s |
| **Total** | — | — | **28** | **24** | **4** | **8** | — |

### 3.2 Détail des 8 fausses alertes du modèle `melihuzunoglu/ppe-detection`

| # | Clip | `track_id` | Timestamp (s) | Type | Cause probable |
| --- | --- | ---: | ---: | --- | --- |
| 1 | `s2.mp4` | 4 | 6.500 | `no_vest` | **Autre (re-tracking)** : perte/réattribution d'ID sur la personne de droite déjà signalée (`id=1`) |
| 2 | `s2.mp4` | 2 | 6.900 | `no_vest` | **Autre (re-tracking)** : perte/réattribution d'ID sur la personne de droite déjà signalée (`id=1`) |
| 3 | `s2.mp4` | 4 | 8.500 | `no_helmet` | **Autre (non-détection casque)** : casque blanc non détecté sur une piste fragmentée (`id=4`) |
| 4 | `S2_1.mp4` | 1 | 6.458 | `no_helmet` | **Autre (non-détection casque)** : casque porté manqué pendant > 3 s sur `id=1` |
| 5 | `S4_1.mp4` | 1 | 4.900 | `no_vest` | **Vue de dos** : gilet orange non détecté sur l'ouvrier vu de dos |
| 6 | `S4_1.mp4` | 1 | 5.000 | `no_helmet` | **Vue de dos** : casque bleu non détecté sur l'ouvrier vu de dos |
| 7 | `S4_1.mp4` | 2 | 5.200 | `no_helmet` | **Vue de dos** : casque bleu non détecté sur le second ouvrier vu de dos |
| 8 | `S4_3.mp4` | 2 | 3.400 | `no_vest` | **Autre (gros plan / cadrage serré)** : gilet partiellement visible non détecté en gros plan |

*(À noter côté manquées/erreurs de confusion : sur `S2_1.mp4`, le tablier gris à bretelles a été pris pour un gilet (`vest=118`), causant 1 infraction manquée ; sur `S1_3.mp4`, certaines casquettes ont été prises pour des casques (`helmet=99`), causant 2 `no_helmet` manquées.)*

### 3.3 Modèle `Hansung-Cho/yolov8-ppe-detection` (YOLOv8n)

| Clip | Résolution / FPS | FPS mesurés | Attendues | Levées (TP) | Manquées (FN) | Fausses alertes (FP) | Observations |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `S1.mp4` | 1280×720 @ 29.97 | 3.83 | 2 | 2 | 0 | 0 | `no_helmet` + `no_vest` à 3.003 s |
| `S1_1.mp4` (`--min-duration 1`) | 3840×2160 @ 25.00 | 0.41 | 2* | 2 | 0 | 0 | `track_id=2` (0.6 s → 1.6 s) ; `id=5,6` fragmentés (< 1 s) |
| `S1_2.mp4` | 3840×2160 @ 29.97 | 1.94 | 2 | 2 | 0 | 2 | Fragmentation `id=1,2` + casquette parfois détectée `helmet=29` |
| `S1_3.mp4` | 3840×2160 @ 29.97 | 2.02 | 10 | 5 | 5 | 0 | `helmet=183` : casquettes fréquemment prises pour des casques |
| `s2.mp4` | 768×432 @ 50.00 | 5.79 | 1 | 1 | 0 | 1 | Fragmentation `id=2` → `id=8` (`no_vest`), 0 `no_helmet` |
| `S2_1.mp4` | 768×432 @ 24.00 | 2.59 | 3 | 3 | 0 | 1 | Tablier gris non confondu (`vest=9`), 1 alerte `id=5` en plus |
| `S3.mp4` | 1920×1080 @ 29.97 | 1.26 | 7 | 7 | 0 | 6 | 1 `no_helmet` doublon + 5 faux `no_vest` |
| `S4.mp4` | 3840×2160 @ 50.00 | 2.57 | 0 | 0 | 0 | 1 | 1 faux `no_vest` (`id=1`) |
| `S4_1.mp4` | 3840×2160 @ 50.00 | 1.89 | 0 | 0 | 0 | 2 | Ouvriers de dos : `no_helmet` + `no_vest` (`id=3`) |
| `S4_2.mp4` | 3840×2160 @ 25.00 | 1.71 | 0 | 0 | 0 | 0 | Aucune fausse alerte |
| `S4_3.mp4` | 1920×1080 @ 25.00 | 2.50 | 0 | 0 | 0 | 1 | 1 faux `no_vest` (`id=1`) en gros plan |
| `S5.mp4` | 3840×2160 @ 50.00 | 2.19 | 1 | 1 | 0 | 0 | 1 `no_vest` (`id=1`) à 3.0 s |
| **Total** | — | — | **28** | **23** | **5** | **14** | — |

*\*Sur `S1_1.mp4`, une seule personne reste suivie ≥ 1 s ; les autres pistes apparaissent < 1 s en fin de clip.*

## 4. Scène 6 — Vérification temporelle (`S1`, `S1_3`, `S2_1`, `S3`, seuil = 3.0 s)

Les durées sont calculées exclusivement par l'horloge vidéo (`timestamp = frame_index / fps_natif`). `S2_1.mp4` et `S3.mp4` ont été relancés avec la journalisation de `track_first_seen`.

| Clip | Modèle | `track_id` | Type | Apparition (s) | Incident (s) | Écart (s) |
| --- | --- | ---: | --- | ---: | ---: | ---: |
| `S1.mp4` | `melihuzunoglu` | 1 | `no_helmet`, `no_vest` | 0.000 | 3.003 | **3.003** |
| `S1.mp4` | `hansung` | 1 | `no_helmet`, `no_vest` | 0.000 | 3.003 | **3.003** |
| `S1_3.mp4` | `melihuzunoglu` | 2 | `no_helmet`, `no_vest` | 0.000 | 3.003 | **3.003** |
| `S1_3.mp4` | `melihuzunoglu` | 3 | `no_helmet`, `no_vest` | 0.334 | 3.337 | **3.003** |
| `S1_3.mp4` | `melihuzunoglu` | 4 | `no_vest` / `no_helmet` | 2.336 (unprot.) | 4.171 / 9.676 | 1.835* / 7.340 |
| `S1_3.mp4` | `hansung` | 2 | `no_vest` | 0.334 (unprot.) | 3.003 | 2.669* |
| `S1_3.mp4` | `hansung` | 3 | `no_helmet`, `no_vest` | 0.334 | 3.337 | **3.003** |
| `S1_3.mp4` | `hansung` | 5 | `no_vest` | 2.169 (unprot.) | 4.004 | 1.835* |
| `S2_1.mp4` | `melihuzunoglu` | 2 | `no_vest` | 0.000 | 3.333 | **3.333** |
| `S2_1.mp4` | `melihuzunoglu` | 1 | `no_helmet` | 0.000 | 6.458 | 6.458 |
| `S2_1.mp4` | `melihuzunoglu` | 4 | `no_vest` | 8.125 | 11.250 | **3.125** |
| `S2_1.mp4` | `hansung` | 1 | `no_vest` | 0.000 | 3.125 | **3.125** |
| `S2_1.mp4` | `hansung` | 2 | `no_vest` | 0.000 | 3.125 | **3.125** |
| `S2_1.mp4` | `hansung` | 3 | `no_vest` | 0.000 | 4.375 | 4.375 |
| `S2_1.mp4` | `hansung` | 5 | `no_vest` | 7.917 | 11.042 | **3.125** |
| `S3.mp4` | `melihuzunoglu` | 1, 2, 5, 6, 7, 8 | `no_helmet` | 0.000 | 3.003 | **3.003** |
| `S3.mp4` | `melihuzunoglu` | 3 | `no_helmet` | 0.000 | 10.844 | 10.844 |
| `S3.mp4` | `hansung` | 1, 3, 4, 5, 6, 7 | `no_helmet` | 0.000 | 3.003 | **3.003** |
| `S3.mp4` | `hansung` | 9 | `no_helmet` | 2.669 | 5.672 | **3.003** |
| `S3.mp4` | `hansung` | 14 | `no_helmet`, `no_vest` | 7.841 | 10.844 | **3.003** |

*\*Sur `S1_3.mp4` (rapport initial sans `track_first_seen`), `unprotected_frames` ne reflétait que la première frame où les deux EPI manquaient simultanément.* Chaque couple `(track_id, violation_type)` n'a déclenché **qu'une seule fois**.

## 5. Scène 7 (simulée) — Intrusion polygonale sur `S4_2.mp4`

- **Caractère simulé** : `S4_2.mp4` (3840×2160, 162 frames @ 25.0 FPS, durée 6.48 s) ne contenant pas de zone interdite réelle, une zone au sol a été **simulée** à partir de [outputs/S4_2_frame.jpg](file:///c:/Users/pc/Desktop/projet_detection_Hares/outputs/S4_2_frame.jpg).
- **Position des pieds mesurée (`melihuzunoglu`)** :

| Temps vidéo | Frame | `track_id = 1` `(x, y)` px | `track_id = 2` `(x, y)` px |
| --- | ---: | --- | --- |
| `t = 0.00 s` | 0 | `(1650.1, 1756.6)` | `(1971.3, 1768.7)` |
| `t = 1.00 s` | 25 | `(1634.6, 1680.4)` | `(1996.9, 1684.5)` |
| `t = 3.00 s` | 75 | `(1573.2, 1656.8)` | `(1949.1, 1652.4)` |
| `t = 5.80 s` | 145 | `(1656.5, 1773.1)` | `(1984.4, 1775.7)` |
| `t = 6.00 s` | 150 | `(1671.3, 1789.8)` | `(1969.1, 1805.6)` |
| `t = 6.40 s` | 160 | `(1661.5, 1810.6)` | `(1941.0, 1837.1)` |

- **Diagnostic** : dans le premier polygone (`y ∈ [1600, 1850]`), les deux personnes étaient **occupantes dès `t = 0 s`** (`y = 1756.6` et `1768.7`), d'où les déclenchements à `t = 1.0 s`.
- **Polygone rapproché redéfini dans [outputs/S4_2_zones.json](file:///c:/Users/pc/Desktop/projet_detection_Hares/outputs/S4_2_zones.json)** :
  `points = [[1500, 1770], [2100, 1770], [2100, 1950], [1500, 1950]]`
  Les deux ouvriers sont **à l'extérieur** de `t = 0.00 s` à `t = 5.60 s`, puis **franchissent** la limite `y = 1770` vers `t = 5.80 s` en marchant vers la caméra (ne restant que `~0.68 s` dans la zone avant la fin du clip à `6.48 s`).
- **Résultat avec `--frame-skip 1 --min-duration 0.4` (`melihuzunoglu`, `1.85 FPS`)** :
  - `track_id=2` : `zone_intrusion` à **`t = 6.16 s`** (`frame_index = 154`)
  - `track_id=1` : `zone_intrusion` à **`t = 6.20 s`** (`frame_index = 155`)
  - **0 infraction EPI** (`no_helmet` / `no_vest`).

## 6. Règle ajoutée, limites observées et recommandation

- **Règle ajoutée (`S4.mp4`)** : `skip_helmet_if_top_clipped=True` (`top_edge_margin_px=5.0`) dans `RuleConfig` ignore l'évaluation du casque lorsque la boîte `person` touche le haut du cadre (`y1 <= 5 px`). *Limite* : un ouvrier réellement sans casque dont la tête sort du cadre ne sera pas signalé.
- **Ce qui n'est PAS mesuré** : FPS GPU (pas de GPU dans le conteneur Phase 2) ; mAP / Précision / Rappel image par image (absence d'annotations bounding-box de référence).
- **Recommandation provisoire** : retenir **`melihuzunoglu/ppe-detection`** pour les Phases 3–5 : sur ces 12 clips évalués à l'œil, il obtient plus de vraies détections (**24 vs 23**), moins de manquées (**4 vs 5**), **presque deux fois moins de fausses alertes (8 vs 14)**, et repose déjà sur **YOLO11**.

## 7. Limites et pistes

- **Origine des fausses alertes** : elles viennent surtout d'EPI portés mais non détectés (vue de dos, gilet orange, gros plan) et de pistes fragmentées par `frame_skip=5`, pas de confusions casquette/casque.
- **Hypothèse non vérifiée** : sur `S3` (`id=3`, incident déclenché à `10.8 s`), il est possible qu'une casquette ait été prise pour un casque avant d'être perdue (non vérifié visuellement image par image).
- **Scène 7 (`S4_2`)** : intrusion simulée, avec polygone et paramètres ajustés ; il s'agit d'une **démonstration de logique**, pas d'une mesure de performance.
- **Pistes pour la Phase 6** :
  - Fine-tuning incluant davantage de vues de dos, gilets orange et gros plans.
  - Seuils de confiance différenciés par classe (`person`, `helmet`, `vest`).
  - Essai de `frame_skip` à `2` ou `3` pour réduire la fragmentation des pistes.
  - Tampon de suivi (`lost_track_buffer`) plus long pour absorber les courtes occlusions/pertes de détection.

