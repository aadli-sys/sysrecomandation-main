from .base import Context, Ranking
from .collaboratifs import CollaboratifKNN
from .popular import Popular
from .tfidf import Tfidf


class HybridCollabContent:
    """Blend of TF-IDF content similarity and User-KNN collaborative predictions."""

    def rank(self, context: Context, limit: int, parameters: dict) -> Ranking:
        alpha = float(parameters.get('alpha', 0.5))
        pool = len(context.ids)
        if pool == 0:
            return Popular().rank(context, limit, parameters)

        content = Tfidf().rank(context, pool, {})
        collab = CollaboratifKNN(mode='user').rank(context, pool, {
            'k': parameters.get('k', 5), 'lambda': parameters.get('lambda', 2.0), 'n_min': parameters.get('n_min', 1)})
        has_c, has_k = content.effective_algorithm == 'tfidf', collab.effective_algorithm == 'collaboratif_knn'

        if not has_c and not has_k:
            return Popular().rank(context, limit, parameters)
        if not has_k:
            return Ranking(content.indices[:limit], content.scores[:limit], 'tfidf',
                           'Hybrid fell back to TF-IDF content similarity (add ratings to activate collaborative signal)', {'content_only': True})
        if not has_c:
            return Ranking(collab.indices[:limit], collab.scores[:limit], 'collaboratif_knn',
                           'Hybrid fell back to User-KNN collaborative filtering (pick genres to activate content signal)', {'collaborative_only': True})

        c_scores = dict(zip(content.indices, content.scores))
        k_scores = dict(zip(collab.indices, collab.scores))
        max_c = max(c_scores.values(), default=1.0) or 1.0
        max_k = max(k_scores.values(), default=10.0) or 10.0
        rows = []
        for idx in range(pool):
            c_norm = c_scores.get(idx, 0.0) / max_c
            k_norm = k_scores.get(idx, 0.0) / max_k
            rows.append((idx, float(alpha * c_norm + (1.0 - alpha) * k_norm), c_norm, k_norm))
        rows.sort(key=lambda r: (-r[1], context.ids[r[0]]))
        top = rows[:limit]
        return Ranking([r[0] for r in top], [r[1] for r in top], 'hybrid_collab_content',
                       f'Hybrid fusion ({int(alpha * 100)}% TF-IDF content + {int((1 - alpha) * 100)}% User-KNN collaborative)',
                       {'alpha': alpha,
                        'content_scores': {context.ids[r[0]]: round(r[2], 4) for r in top},
                        'collaborative_scores': {context.ids[r[0]]: round(r[3], 4) for r in top}})
