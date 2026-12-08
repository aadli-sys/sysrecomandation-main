"""
Factorisation matricielle avec biais (SGD), adaptée de
notebooks/Atelier_Factorisation_Matricielle_Recommandation.ipynb.

    r̂(u,i) = μ + b_u + b_i + p_u · q_i

Mises à jour SGD pour chaque note observée (e = r - r̂ ; les anciennes valeurs de p_u et q_i servent aux deux mises à jour) :
    b_u += η (e - λ b_u)      b_i += η (e - λ b_i)
    p_u += η (e q_i - λ p_u)  q_i += η (e p_u - λ q_i)

Écarts volontaires par rapport au notebook (service en ligne, sans jeu de test séparé) :
  1. une note par utilisateur (≥ 3 notes) est mise de côté et sert uniquement à mesurer la RMSE de validation
     (affichée dans les métadonnées) ;
  2. le modèle final est entraîné sur TOUTES les notes pendant `epochs` époques : sur un catalogue aussi petit,
     la validation est trop bruitée pour choisir l'époque (elle retient souvent l'époque 0 = biais seuls) ;
  3. utilisateur sans note : pas de vecteur appris -> repli explicite sur la popularité (jamais un vecteur aléatoire).
"""
from functools import lru_cache

import numpy as np

from .base import Context, Ranking
from .collaboratifs import CollaboratifKNN
from .popular import Popular

SEED = 42


def _rmse(pairs, mu, bu, bi, P, Q):
    if not pairs:
        return float('nan')
    return float(np.sqrt(np.mean([(r - (mu + bu[u] + bi[i] + P[u] @ Q[i])) ** 2 for u, i, r in pairs])))


def _sgd(train, m, n, k, eta, reg, epochs, seed, val=()):
    """Entraîne et retourne (mu, bu, bi, P, Q, meilleure_époque_sur_validation)."""
    rng = np.random.default_rng(seed)
    mu = float(np.mean([r for _, _, r in train]))
    bu, bi = np.zeros(m), np.zeros(n)
    P, Q = rng.normal(0, 0.1, (m, k)), rng.normal(0, 0.1, (n, k))
    best_epoch, best_score = 0, float('inf')
    for epoch in range(epochs + 1):
        if val:
            score = _rmse(val, mu, bu, bi, P, Q)
            if score < best_score:
                best_epoch, best_score = epoch, score
        if epoch == epochs:
            break
        for idx in rng.permutation(len(train)):
            u, i, r = train[idx]
            p, q = P[u].copy(), Q[i].copy()
            e = r - (mu + bu[u] + bi[i] + p @ q)
            bu[u] += eta * (e - reg * bu[u])
            bi[i] += eta * (e - reg * bi[i])
            P[u] += eta * (e * q - reg * p)
            Q[i] += eta * (e * p - reg * q)
    return mu, bu, bi, P, Q, best_epoch


@lru_cache(maxsize=32)
def train_model(rows, k, eta, reg, epochs):
    """rows = ((user, item, rating), ...) trié. Mis en cache : mêmes notes + mêmes paramètres = même modèle."""
    users = sorted({u for u, _, _ in rows})
    items = sorted({i for _, i, _ in rows})
    uidx, iidx = {u: x for x, u in enumerate(users)}, {i: x for x, i in enumerate(items)}
    obs = [(uidx[u], iidx[i], float(r)) for u, i, r in rows]
    rng = np.random.default_rng(SEED)

    per_user = {}
    for pos, (u, _, _) in enumerate(obs):
        per_user.setdefault(u, []).append(pos)
    held = {pos[int(rng.integers(len(pos)))] for _, pos in sorted(per_user.items()) if len(pos) >= 3}
    train = [o for p, o in enumerate(obs) if p not in held]
    val = [obs[p] for p in sorted(held)]

    rmse_val, best_epoch, bias_only_val = float('nan'), None, float('nan')
    if val and train:
        mu_v, bu_v, bi_v, P_v, Q_v, best_epoch = _sgd(train, len(users), len(items), k, eta, reg, epochs, SEED, val)
        rmse_val = _rmse(val, mu_v, bu_v, bi_v, P_v, Q_v)

    mu, bu, bi, P, Q, _ = _sgd(obs, len(users), len(items), k, eta, reg, epochs, SEED)
    return {'model': (mu, bu, bi, P, Q), 'uidx': uidx, 'iidx': iidx, 'best_epoch': best_epoch,
            'rmse_train': _rmse(obs, mu, bu, bi, P, Q), 'rmse_val': rmse_val}


class MatrixFactorization:
    def rank(self, context: Context, limit: int, parameters: dict) -> Ranking:
        k = int(parameters.get('k', 2))
        eta = float(parameters.get('eta', 0.02))
        reg = float(parameters.get('lambda', 0.03))
        epochs = int(parameters.get('epochs', 200))

        matrix = CollaboratifKNN()._build_matrix(context)
        if matrix.empty:
            return Popular().rank(context, limit, parameters)
        rows = tuple(sorted((str(u), str(i), float(r)) for u in matrix.index for i, r in matrix.loc[u].dropna().items() if r > 0))
        if len(rows) < 3:
            return Popular().rank(context, limit, parameters)

        fit = train_model(rows, k, eta, reg, epochs)
        mu, bu, bi, P, Q = fit['model']
        uidx, iidx = fit['uidx'], fit['iidx']
        ids, pop = list(context.ids), context.popularity
        info = {'k': k, 'eta': eta, 'lambda': reg, 'epochs': epochs, 'n_ratings': len(rows),
                'rmse_train': round(fit['rmse_train'], 4),
                'rmse_validation': None if np.isnan(fit['rmse_val']) else round(fit['rmse_val'], 4)}

        def top(score_by_index):
            order = sorted(range(len(ids)), key=lambda x: (-score_by_index[x], -(pop[x] if pop else 0), ids[x]))[:limit]
            return order, [float(score_by_index[x]) for x in order]

        target = context.user_id or ('__active_user__' if context.user_ratings else '')
        if target and target in uidx:
            u = uidx[target]
            scores, parts = [], {}
            for x, item_id in enumerate(ids):
                j = iidx.get(item_id)
                item_bias, affinity = (float(bi[j]), float(P[u] @ Q[j])) if j is not None else (0.0, 0.0)
                scores.append(mu + bu[u] + item_bias + affinity)
                parts[item_id] = {'mu': float(mu), 'user_bias': float(bu[u]), 'item_bias': item_bias, 'affinity': affinity}
            order, vals = top(scores)
            for x in order:
                parts[ids[x]]['predicted'] = float(np.clip(scores[x], 1, 10))
            return Ranking(order, vals, 'matrix_factorization',
                           f'Biased matrix factorization (k={k}, λ={reg}) trained with SGD on {len(rows)} ratings',
                           {**info, 'mode': 'personalized', 'breakdown': {ids[x]: parts[ids[x]] for x in order}})

        seeds = [iidx[s] for s in context.seed_item_ids if s in iidx]
        if seeds:
            anchor = Q[seeds].mean(axis=0)
            norm = np.linalg.norm(anchor)
            if norm > 0:
                scores = []
                for item_id in ids:
                    j = iidx.get(item_id)
                    denom = norm * np.linalg.norm(Q[j]) if j is not None else 0
                    scores.append(float(anchor @ Q[j] / denom) if denom > 0 else -1.0)
                order, vals = top(scores)
                return Ranking(order, vals, 'matrix_factorization',
                               f'Item latent-space similarity from matrix factorization (k={k}, λ={reg})', {**info, 'mode': 'item_similarity'})
        return Popular().rank(context, limit, parameters)
