# AniMatch — Find your next obsession

Application web de découverte d'**anime et de manga** avec des algorithmes de recommandation
**transparents** : chaque carte explique pourquoi un titre est proposé. Le projet est issu de
`sysrecomandation` (moteur de recommandation existant, conservé) et a été étendu en plateforme
complète (catalogue, API publique, interface sombre type streaming, administration).

## 1. Architecture

| Service | Technologie | Rôle |
|---|---|---|
| `web` | nginx + React/Vite/TypeScript | Interface (port **8013**), proxy `/api` vers l'API |
| `api` | FastAPI + SQLAlchemy + Alembic | Catalogue, recommandations, admin, analytics |
| `db` | PostgreSQL 17 | Données |
| `minio` | MinIO (port 9010) | Stockage des fichiers téléversés (admin existant) |

```
animatch/
├── backend/app/
│   ├── main.py                  # API publique (catalogue) + routes existantes
│   ├── recommender_routes.py    # /recommendations, /similar, /moods, /rankings, /algorithms
│   ├── admin_titles.py          # ajout de titres + image de présentation
│   ├── catalog_data.py, seed.py # 44 titres + 6 profils de notes d'exemple
│   ├── moods.py, external_api.py
│   └── recommenders/            # tous les algorithmes (voir §4)
├── backend/migrations/versions/0004_animatch.py
├── frontend/src/                # pages, composants, API, liste locale
├── notebooks/                   # notebooks sources des algorithmes
└── compose.yaml, .env
```

## 2. Démarrage (Docker)

```bash
docker compose up -d --build      # tous les services, sans nom de service
```

Puis ouvrir **http://localhost:8013**. Le premier démarrage applique les migrations (jusqu'à `0004`)
et charge le catalogue. Administration : `/admin` avec `ADMIN_EMAIL` / `ADMIN_PASSWORD` du fichier `.env`.

Commandes utiles : `docker compose ps`, `docker compose logs -f api`, `docker compose down` (`-v` efface aussi les données).

Options du `.env` :
- `INSTALL_SEMANTIC=true` : installe les embeddings (image ~2 Go) ; sinon les algorithmes sémantiques sont grisés.
- `AUTO_POSTERS=false` : désactive la récupération automatique des couvertures.

## 3. Fonctionnalités

**Pages** : `/` accueil (recommandations, tendances) · `/anime` et `/manga` (recherche, filtres genre / note / année /
statut / format / longueur, tri) · `/anime/:id`, `/manga/:id` (détail, note, favoris, titres similaires) ·
`/similar/:slug` (« anime comme X ») · `/mood` (8 humeurs) · `/top-anime` (classements) · `/watchlist` (liste de visionnage
et de lecture) · `/about` (explication des algorithmes) · `/admin`.

**Données** : 44 titres réels (32 anime, 12 manga/manhwa) avec genres, tags, note, nombre de membres, année, statut,
épisodes/chapitres, studio. 6 profils de notes d'exemple permettent aux algorithmes collaboratifs de fonctionner dès le premier lancement.

**Liste et notes** : sans compte, enregistrées dans le navigateur (`localStorage`) et envoyées aux algorithmes ;
avec un compte, synchronisées côté serveur.

**Images** : récupération automatique des couvertures via AniList puis Jikan (si l'API a accès à Internet), avec repli
sur une carte générée avec le titre. Dans `/admin` › *Add an anime or manga*, on ajoute un titre avec son image
(upload PNG/JPEG/WebP ≤ 5 Mo ou URL) et on peut changer l'image de chaque titre.

**API publique (sans login)** : `GET /catalog`, `/catalog/{id_or_slug}`, `/recommendations`, `POST /recommendations`,
`/similar/{id_or_slug}`, `/moods`, `/moods/{id}`, `/rankings`, `/algorithms`. Routes admin : `/admin/...`.
Documentation interactive : `/api/docs`.

## 4. Algorithmes

Chaque algorithme renvoie ses résultats avec une explication. Quand un algorithme n'a pas de signal exploitable
(pas de notes, pas de genres…), il **bascule explicitement** sur la popularité (`fallback: true`, avertissement affiché) :
jamais de repli silencieux. Tous sont visibles dans *About* et réglables dans l'*Algorithm Lab* de l'admin.

### 4.1 Conservés du projet d'origine

| id | Famille | Principe |
|---|---|---|
| `tfidf` | Contenu | TF-IDF + similarité cosinus entre ton profil et les métadonnées (titre, genres, tags, studio, synopsis) |
| `tfidfV2` | Contenu | Seconde variante TF-IDF, conservée pour la comparaison (corrigée) |
| `tfidf_mmr` | Contenu | TF-IDF + MMR : diversifie la liste pour éviter les doublons d'une même franchise |
| `embeddings` | Contenu | Embeddings sémantiques multilingues (Sentence Transformers) + cosinus |
| `embeddings_mmr` | Contenu | Embeddings + MMR |
| `hybrid_content_mmr` | Contenu | Fusion TF-IDF + embeddings, puis MMR |
| `content` | Référence | Recouvrement de mots-clés (Jaccard) |
| `popular` | Référence | Popularité (membres + interactions), non personnalisé |

### 4.2 Ajoutés : filtrage collaboratif

Source : `notebooks/collaboratif_recommander_sys.ipynb`.

- **`collaboratif_knn`** (User-KNN) : corrélation de Pearson entre utilisateurs avec *shrinkage*
  `sim × min(|overlap|, λ) / λ`, puis prédiction
  `mean_u + Σ sim·(r_v,i − mean_v) / Σ|sim|` sur les `k` voisins. Paramètres : `k`, `lambda`, `n_min`.
  Corrigé par rapport à la version d'origine : plus de base de données codée en dur, notes injectées via le contexte,
  paramètres déclarés, repli honnête sur la popularité.
- **`item_knn`** (Item-KNN) : corrélation entre titres (mêmes notes), prédiction
  `Σ sim(i,j)·r_u,j / Σ|sim(i,j)|`. Sert aussi à « anime comme X ».

### 4.3 Ajouté : factorisation matricielle avec biais

Source : `notebooks/Atelier_Factorisation_Matricielle_Recommandation.ipynb`.

- **`matrix_factorization`** : `r̂(u,i) = μ + b_u + b_i + p_u · q_i` (moyenne, biais utilisateur, biais titre, affinité
  entre deux vecteurs de `k` facteurs appris). Apprentissage par SGD sur les notes observées uniquement :
  `b_u += η(e − λb_u)`, `b_i += η(e − λb_i)`, `p_u += η(e·q_i − λp_u)`, `q_i += η(e·p_u − λq_i)` avec `e = r − r̂`.
  Paramètres : `k` (2), `eta` (0,02), `lambda` (0,03), `epochs` (200).
- Écarts avec le notebook : une note par utilisateur sert à afficher une RMSE de validation, mais le modèle final est
  entraîné sur toutes les notes ; utilisateur sans note → popularité (jamais de vecteur aléatoire) ;
  « titres similaires » via le cosinus entre vecteurs de titres.
- La carte détaille la prédiction : moyenne + biais utilisateur + biais titre + affinité latente.

### 4.4 Ajouté : hybride

- **`hybrid_collab_content`** : `score = α·norm(TF-IDF) + (1 − α)·norm(User-KNN)`. Si un des deux signaux manque,
  il se replie sur l'autre, en l'indiquant.

### 4.5 Ajoutés : Filters & Rules (sans apprentissage)

| id | Principe | Paramètres (défaut) |
|---|---|---|
| `genre_filter` | Garde les titres avec au moins `min_matches` genres du profil et une note ≥ `min_rating` ; tri par genres communs, puis note | `min_matches` (1), `min_rating` (0) |
| `rule_scoring` | Points : `w_g·#genres + w_t·#tags + w_r·note/10 + w_y·récence` ; la carte détaille chaque contribution | `genre_weight` (3), `tag_weight` (1), `rating_weight` (2), `recency_weight` (0,5) |
| `hidden_gems` | Note ≥ `min_rating` et popularité sous un percentile du catalogue (même liste pour tous) | `min_rating` (8,5), `popularity_percentile` (50) |

Un filtre trop strict peut renvoyer zéro titre : c'est affiché tel quel.

### 4.6 Humeurs

Les 8 humeurs (Exciting, Emotional, Relaxing, Dark, Funny, Romantic, Inspiring, Nostalgic) sont une table lisible
humeur → genres + tags (`moods.py`). Elles se combinent avec TF-IDF, `genre_filter`, `rule_scoring`, etc.

## 5. Tests

```bash
cd backend && pip install -r requirements-dev.txt && pytest
cd frontend && npm ci && npm run typecheck && npm test
```

## 6. Limites connues

- Avec les 6 profils d'exemple (~44 notes), les algorithmes collaboratifs reflètent surtout la popularité et les biais
  des titres ; ils se personnalisent mieux avec de vraies notes.
- Les couvertures automatiques exigent un accès Internet côté API.
- Cette version a été écrite sans pouvoir lancer Docker, le build du frontend ni la suite `pytest` complète : les
  algorithmes ont été vérifiés en local, le reste doit l'être au premier `docker compose up --build`.#   s y s r e c o m a n d a t i o n - m a i n  
 