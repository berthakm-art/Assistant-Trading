# Northstar Market Terminal

Application d'analyse financière multi-marchés. Les signaux, calculs et simulations sont des outils d'étude : l'application n'envoie aucun ordre et ne se connecte à aucun compte de courtage.

## Architecture

- `src/` : interface React + TypeScript + Vite, graphique TradingView Lightweight Charts.
- `backend/app/providers/` : contrat commun, connecteurs, client HTTP avec cache/retry/limitation de requêtes et registre isolant les erreurs fournisseur.
- `backend/app/market_catalog.py` : catégories, catalogue normalisé et validation des chandeliers OHLCV.
- `backend/app/` : API FastAPI, indicateurs, analyse heuristique, calculs de risque, backtest et modèles SQLAlchemy.
- `backend/migrations/` : migrations Alembic pour les trades, alertes, listes de surveillance, paramètres utilisateur et chandeliers historiques.

## État des fournisseurs

| Fournisseur | Marchés préparés | État dans cette version |
| --- | --- | --- |
| Binance Spot | Crypto Spot | Connecteur catalogue/cours/chandeliers public; sa disponibilité réelle dépend du réseau et de la région. Futures non intégrés. |
| Twelve Data | Crypto, Forex, actions, matières premières, indices selon le catalogue fournisseur | Connecteur de recherche/candeliers; requiert `TWELVE_DATA_API_KEY`. La couverture, les fréquences, les limites, les droits et le forfait dépendent du compte et n'ont pas été validés sans clé. |
| Obligations | Obligations et taux | Non connecté; le diagnostic indique `DISCONNECTED`, aucune donnée n'est simulée. |
| Kraken, Coinbase, Finnhub, Polygon | Adaptateurs à venir | Pas d'adaptateur opérationnel. |

Un statut `CONNECTED` confirme la connexion/diagnostic du fournisseur, pas la disponibilité de chaque symbole ni une cotation temps réel. Le catalogue est renseigné uniquement par les fournisseurs interrogés. Les cours absents restent nuls ou sont exclus; les erreurs ne sont pas remplacées par des valeurs fictives. Les chandeliers sont vérifiés pour OHLC, timestamps, trous de série et retard. Les diagnostics sont consultables via `GET /api/providers/diagnostics`; PostgreSQL via `GET /api/storage/diagnostics`.

Les appels sont explicitement liés au fournisseur et à la catégorie choisis. Aucun basculement automatique n'est fait entre fournisseurs aux symboles, unités, licences et sessions potentiellement incompatibles. Le cache et la limitation de débit sont en mémoire et par processus, pas distribués; aucun flux WebSocket n'est fourni.

## Installation locale

Prérequis : Node.js 20+ et Python 3.11+.

```bash
npm install
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -r backend/requirements.txt
cp .env.example .env
```

Ajouter la clé Twelve Data uniquement à l'environnement backend dans `.env` si un compte autorisé est disponible. Ne jamais placer cette clé dans le frontend ou dans un dépôt public. Laisser `DATABASE_URL` vide désactive le stockage PostgreSQL.

Lancer l'API et l'interface dans deux terminaux :

```bash
uvicorn app.main:app --app-dir backend --reload --env-file .env
npm run dev
```

Ouvrir l'URL Vite (par défaut `http://localhost:5173`). OpenAPI : `http://127.0.0.1:8000/docs`. Le frontend transmet `/api` à FastAPI en développement.

### PostgreSQL et migrations

Configurer `DATABASE_URL` avec le pilote psycopg, par exemple `postgresql+psycopg://user:password@localhost:5432/northstar`, puis lancer :

```bash
cd backend
../.venv/bin/alembic upgrade head
```

La connexion PostgreSQL, les migrations et les opérations CRUD du journal, des alertes et des favoris sont implémentées. L'interface conserve une copie locale de récupération et synchronise les données avec PostgreSQL lorsqu'il est connecté.
Pour une instance locale avec Docker :

```bash
docker run --detach --name northstar-postgres \
  -e POSTGRES_USER=northstar \
  -e POSTGRES_PASSWORD=northstar-local \
  -e POSTGRES_DB=northstar \
  -p 5432:5432 postgres:16-alpine
DATABASE_URL='postgresql+psycopg://northstar:northstar-local@127.0.0.1:5432/northstar' \
  .venv/bin/alembic -c backend/alembic.ini upgrade head
```

Le backend expose les opérations CRUD `GET/POST/PATCH/DELETE` pour le journal, les alertes et les favoris sous `/api/journal`, `/api/alerts` et `/api/watchlist`. L'identifiant courant est envoyé via `X-User-ID`; cette version ne fournit pas encore d'authentification utilisateur. Les migrations ajoutent les métadonnées de catégorie aux favoris. L'interface conserve une copie `localStorage` jusqu'à la disponibilité de PostgreSQL, puis migre les listes locales vers l'utilisateur `local-user`.

## Vérification

```bash
npm run build
cd backend && ../.venv/bin/python -m pytest
```

## Fonctionnalités et limites

Le backend fournit SMA/EMA, RSI et ATR de Wilder, MACD, une analyse heuristique BUY/SELL/WAIT, un calculateur de risque paramétré et un backtest SMA 20/50 avec frais/slippage simplifiés. Le journal, les favoris et alertes de prix sont locaux au navigateur; les alertes sont évaluées à l'actualisation. Les données de backtest sont limitées aux chandeliers retournés par le fournisseur. Les valeurs de risque spécifiques aux contrats, pips, ticks et devises doivent être vérifiées et renseignées par l'utilisateur.

Les clés API sont lues côté backend; `.env.example` ne contient aucun secret. La disponibilité réseau de Binance, l'accès réel Twelve Data, ses tarifs/droits et les sources obligataires restent à vérifier dans un environnement configuré. Cette version ne possède ni authentification, ni WebSocket, ni stockage utilisateur actif en base, ni exécution de transactions.
