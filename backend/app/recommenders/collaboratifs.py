import numpy as np
import pandas as pd

from .base import Context, Ranking
from .popular import Popular


class CollaboratifKNN:
    """User-KNN / Item-KNN (Pearson + shrinkage), adapté de collaboratif_recommander_sys.ipynb."""

    def __init__(self, mode='user'):
        self.mode = mode

    def _build_matrix(self, context: Context) -> pd.DataFrame:
        rows = list(context.collaborative_ratings)
        active = context.user_id or ('__active_user__' if context.user_ratings else '')
        if active and context.user_ratings:
            existing = {(u, i): r for u, i, r in rows}
            for item_id, rating in context.user_ratings:
                existing[(active, item_id)] = float(rating)
            rows = [(u, i, r) for (u, i), r in existing.items()]
        if not rows:
            return pd.DataFrame()
        df = pd.DataFrame(rows, columns=['userId', 'itemId', 'rating'])
        return df.pivot_table(index='userId', columns='itemId', values='rating', aggfunc='mean')

    @staticmethod
    def _pearson_and_shrinkage(v1, v2, lambda_p):
        if len(v1) == 0:
            return 0.0
        a, b = v1 - np.mean(v1), v2 - np.mean(v2)
        den = np.sqrt(np.sum(a ** 2) * np.sum(b ** 2))
        sim = 0.0 if den == 0 else float(np.sum(a * b) / den)
        return sim * min(len(v1), lambda_p) / lambda_p

    @staticmethod
    def _top(context, scores_by_id, limit):
        ids = list(context.ids)
        pop = context.popularity
        pairs = sorted(
            ((i, scores_by_id.get(item, 0.0)) for i, item in enumerate(ids)),
            key=lambda x: (-x[1], -(pop[x[0]] if pop else 0), ids[x[0]]),
        )[:limit]
        return [p[0] for p in pairs], [p[1] for p in pairs]

    def _rank_similar_items(self, matrix, context, limit, k, lambda_p, n_min):
        seed_ids = [s for s in context.seed_item_ids if s in matrix.columns]
        if not seed_ids:
            return None
        scores, overlaps = {}, {}
        for item_id in context.ids:
            if item_id in seed_ids or item_id not in matrix.columns:
                continue
            sims, best = [], 0
            for sid in seed_ids:
                pair = matrix[[sid, item_id]].dropna()
                if len(pair) < n_min:
                    continue
                sim = self._pearson_and_shrinkage(pair[sid].values, pair[item_id].values, lambda_p)
                if sim > 0:
                    sims.append(sim)
                    best = max(best, len(pair))
            if sims:
                scores[item_id], overlaps[item_id] = float(np.mean(sims)), best
        if not scores:
            return None
        indices, vals = self._top(context, scores, limit)
        return Ranking(indices, vals, 'item_knn' if self.mode == 'item' else 'collaboratif_knn',
                       f'Collaborative Item-KNN similarity (λ={lambda_p}, min overlap={n_min}) from shared user ratings',
                       {'k': k, 'lambda': lambda_p, 'n_min': n_min, 'overlaps': overlaps})

    def _rank_item_knn_user(self, matrix, target, context, limit, k, lambda_p, n_min):
        if target not in matrix.index:
            return None
        user_row = matrix.loc[target].dropna()
        if user_row.empty:
            return None
        preds, counts = {}, {}
        for item_id in context.ids:
            if item_id not in matrix.columns or item_id in user_row.index:
                continue
            neigh = []
            for rated_id, rating in user_row.items():
                if rated_id not in matrix.columns:
                    continue
                pair = matrix[[item_id, rated_id]].dropna()
                if len(pair) < n_min:
                    continue
                sim = self._pearson_and_shrinkage(pair[item_id].values, pair[rated_id].values, lambda_p)
                if sim > 0:
                    neigh.append((rated_id, sim, float(rating)))
            neigh = sorted(neigh, key=lambda x: (-x[1], x[0]))[:k]
            den = sum(abs(s) for _, s, _ in neigh)
            if neigh and den > 0:
                preds[item_id] = float(sum(s * r for _, s, r in neigh) / den)
                counts[item_id] = len(neigh)
        if not preds:
            return None
        indices, vals = self._top(context, preds, limit)
        return Ranking(indices, vals, 'item_knn', f'Collaborative Item-KNN (k={k}, λ={lambda_p}) based on items you rated',
                       {'k': k, 'lambda': lambda_p, 'n_min': n_min, 'neighbors': counts})

    def rank(self, context: Context, limit: int, parameters: dict) -> Ranking:
        k = int(parameters.get('k', 5))
        lambda_p = float(parameters.get('lambda', 2.0))
        n_min = int(parameters.get('n_min', 1))

        matrix = self._build_matrix(context)
        if matrix.empty:
            return Popular().rank(context, limit, parameters)

        # "Anime like X": item-to-item mode, no personal ratings needed.
        if context.seed_item_ids and not context.user_ratings and not context.user_id:
            res = self._rank_similar_items(matrix, context, limit, k, lambda_p, n_min)
            return res if res is not None else Popular().rank(context, limit, parameters)

        target = context.user_id or ('__active_user__' if context.user_ratings else context.profile)
        if target not in matrix.index:
            if context.seed_item_ids:
                res = self._rank_similar_items(matrix, context, limit, k, lambda_p, n_min)
                if res is not None:
                    return res
            return Popular().rank(context, limit, parameters)

        if self.mode == 'item':
            res = self._rank_item_knn_user(matrix, target, context, limit, k, lambda_p, n_min)
            return res if res is not None else Popular().rank(context, limit, parameters)

        # User-KNN
        ids = list(context.ids)
        user_series = matrix.loc[target]
        rated_mask = user_series.notna() & (user_series > 0)
        if not rated_mask.any():
            return Popular().rank(context, limit, parameters)
        mean_u = float(user_series[rated_mask].mean())
        candidates = [i for i in ids if i in matrix.columns and not rated_mask.get(i, False)]
        if not candidates:
            candidates = [i for i in ids if i in matrix.columns]

        predicted, neighbor_count = {}, {}
        for item_id in candidates:
            raters = [v for v in matrix[matrix[item_id].notna() & (matrix[item_id] > 0)].index if v != target]
            scored = []
            for v in raters:
                v_series = matrix.loc[v]
                common = [c for c in matrix.columns if c != item_id and rated_mask.get(c, False)
                          and pd.notna(v_series.get(c)) and v_series.get(c, 0) > 0]
                if len(common) < n_min:
                    continue
                sim = self._pearson_and_shrinkage(user_series[common].values.astype(float), v_series[common].values.astype(float), lambda_p)
                scored.append((v, sim))
            scored = sorted(scored, key=lambda x: (-x[1], x[0]))[:k]
            num = den = 0.0
            pos = 0
            for v, sim in scored:
                if sim > 0:
                    pos += 1
                    v_rated = matrix.loc[v]
                    v_valid = v_rated[v_rated.notna() & (v_rated > 0)]
                    mean_v = float(v_valid.mean()) if not v_valid.empty else 0.0
                    num += sim * (float(matrix.loc[v, item_id]) - mean_v)
                    den += abs(sim)
            if den > 0:
                predicted[item_id] = float(mean_u + num / den)
                neighbor_count[item_id] = pos
        if not predicted:
            return Popular().rank(context, limit, parameters)

        indices, vals = self._top(context, predicted, limit)
        return Ranking(indices, vals, 'collaboratif_knn', f'Collaborative User-KNN (k={k}, λ={lambda_p}) based on users with similar rating patterns',
                       {'k': k, 'lambda': lambda_p, 'n_min': n_min, 'neighbors': neighbor_count})
