# Northstar Market Terminal

Première version exploitable d'un terminal d'analyse multi-marchés. L'application n'envoie **aucun ordre** : les signaux, calculs et simulations sont des outils d'étude, jamais des recommandations.

## Contenu livré

- Frontend React + TypeScript + Vite, thème sombre responsive et graphiques TradingView Lightweight Charts.
- API FastAPI séparée, avec connecteur de données publiques Binance Spot pour les chandeliers et cotations crypto.
- Indicateurs SMA, EMA, RSI de Wilder, ATR de Wilder et MACD; valeurs indisponibles laissées à `null` pendant la période d'amorçage.
- Signal heuristique BUY / SELL / WAIT qui expose ses critères et son score sans le présenter comme une probabilité validée.
- Calcul de taille paramétrable (LONG/SHORT, multiplicateur, conversion de devise, frais, levier) avec validation des niveaux.
- Backtest pédagogique SMA 20/50 exécuté à l'ouverture de la bougie suivante, avec frais et slippage simplifiés.
- Marchés de démonstration listés sans cours lorsque le fournisseur est absent; favoris, journal de clôtures et alertes de prix conservés dans le navigateur.

## Installation locale

Prérequis : Node.js 20+ et Python 3.11+.

```bash
npm install
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -r backend/requirements.txt
cp .env.example .env               # facultatif
```

Dans deux terminaux, lancer l'API puis l'interface :

```bash
uvicorn app.main:app --app-dir backend --reload
npm run dev
```

Ouvrir l'URL Vite affichée (par défaut `http://localhost:5173`). La documentation OpenAPI est sur `http://127.0.0.1:8000/docs`. Le frontend transmet `/api` à FastAPI en développement.
Si vous souhaitez charger les valeurs de `.env`, démarrez Uvicorn avec `--env-file .env` après avoir créé ce fichier à partir de `.env.example`.

## Vérification

```bash
npm run build
cd backend && ../.venv/bin/python -m pytest
```

## Couverture des données et limites

À ce stade, **seul Binance Spot** est connecté, sur les crypto-actifs de la liste de suivi du projet. Les informations crypto sont des données de marché publiques et peuvent être indisponibles selon la région, le réseau ou le fournisseur; les erreurs restent visibles dans l'application. Forex, actions, indices, matières premières et taux n'ont pas encore de fournisseur : ils apparaissent sans prix réel. Aucun chiffre artificiel n'est affiché pour les remplacer. Binance Futures, flux WebSocket et fournisseurs alternatifs ne sont pas encore branchés.

Les valeurs 24 h et chandeliers comportent l'horodatage et la provenance retournés/associés au fournisseur. Les alertes navigateur ne sont évaluées qu'au rafraîchissement réussi de l'application. Journal, favoris et alertes sont enregistrés dans `localStorage` : ils ne sont ni synchronisés ni sauvegardés sur un serveur.

Le backtest est limité aux chandeliers récents renvoyés par l'API publique; il ne dispose pas d'une plage historique sélectionnable, d'un portefeuille multi-actifs ou d'une validation hors échantillon. Les frais/slippage sont des paramètres simplifiés. Le modèle de risque utilise les multiplicateurs et conversions explicitement saisis : confirmer les unités (contrat, pip/tick, devise de compte) auprès du fournisseur.

## Prochaines étapes de l'architecture

1. Ajouter des adaptateurs officiels distincts pour les fournisseurs crypto, actions/Forex et matières premières; vérifier couverture, droit d'usage, latence, limitations et fuseaux avant affichage.
2. Ajouter un stockage PostgreSQL avec SQLAlchemy/Alembic et une authentification avant de persister les données utilisateurs côté serveur.
3. Étendre l'analyse (ADX, bandes, niveaux, volume), les filtres du scanner, alertes en arrière-plan, backtest configurable et tests de validation hors échantillon.
4. Ajouter cache, WebSocket si autorisé par le fournisseur, observabilité, quotas et déploiement.

Les variables configurables sans secrets se trouvent dans `.env.example`. Ne jamais placer de clés privées dans le frontend. Cette version ne possède pas de routes d'exécution ou de connexion de courtage.
