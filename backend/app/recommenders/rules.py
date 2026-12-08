"""
Famille « Filters & Rules » : règles explicites et lisibles, sans apprentissage.
Chaque résultat peut être expliqué par les règles qui l'ont retenu.
"""
import numpy as np

from .base import Context, Ranking
from .popular import Popular


def _meta(context: Context, idx: int):
    return context.item_meta[idx] if idx < len(context.item_meta) else ((), (), 0.0, 0, '')


def _profile(context: Context):
    """Genres (reconnus dans le catalogue) et tags du profil : intérêts déclarés + titres de référence."""
    catalog_genres = {g.lower() for meta in context.item_meta for g in meta[0]}
    interests = {i.strip().lower() for i in context.interests if i.strip()}
    genres, tags = interests & catalog_genres, set(interests)
    for seed_genres, seed_tags in context.seed_meta:
        genres |= {g.lower() for g in seed_genres}
        tags |= {t.lower() for t in seed_tags}
    return genres, tags


def _tie(context: Context, idx: int):
    return (-(context.popularity[idx] if context.popularity else 0), context.ids[idx])


class GenreFilter:
    """Filtre dur : garde les titres partageant assez de genres avec le profil et une note minimale."""

    def rank(self, context: Context, limit: int, parameters: dict) -> Ranking:
        min_matches = int(parameters.get('min_matches', 1))
        min_rating = float(parameters.get('min_rating', 0))
        genres, _ = _profile(context)
        if not context.item_meta or not genres:
            return Popular().rank(context, limit, parameters)

        rows, matched = [], {}
        for idx, item_id in enumerate(context.ids):
            item_genres, _tags, rating, _year, _media = _meta(context, idx)
            hit = [g for g in item_genres if g.lower() in genres]
            if len(hit) >= min_matches and rating >= min_rating:
                rows.append((idx, len(hit), rating))
                matched[item_id] = hit
        rows.sort(key=lambda r: (-r[1], -r[2], *_tie(context, r[0])))
        top = rows[:limit]
        return Ranking([r[0] for r in top], [float(r[1] + r[2] / 11) for r in top], 'genre_filter',
                       f"Filter: at least {min_matches} of [{', '.join(sorted(genres))}] and rating ≥ {min_rating:g}; sorted by matches, then rating",
                       {'min_matches': min_matches, 'min_rating': min_rating, 'candidates': len(rows),
                        'matched': {context.ids[r[0]]: matched[context.ids[r[0]]] for r in top}})


class RuleScoring:
    """Score à points : chaque règle rapporte des points pondérés, le total classe les titres."""

    def rank(self, context: Context, limit: int, parameters: dict) -> Ranking:
        weights = {'genres': float(parameters.get('genre_weight', 3)), 'tags': float(parameters.get('tag_weight', 1)),
                   'rating': float(parameters.get('rating_weight', 2)), 'recency': float(parameters.get('recency_weight', 0.5))}
        genres, tags = _profile(context)
        if not context.item_meta or not (genres or tags) or sum(weights.values()) == 0:
            return Popular().rank(context, limit, parameters)

        years = [m[3] for m in context.item_meta if m[3]]
        low, high = (min(years), max(years)) if years else (0, 0)
        rows = []
        for idx in range(len(context.ids)):
            item_genres, item_tags, rating, year, _media = _meta(context, idx)
            hit_genres = [g for g in item_genres if g.lower() in genres]
            hit_tags = [t for t in item_tags if t.lower() in tags]
            if not hit_genres and not hit_tags:
                continue
            parts = {'genres': weights['genres'] * len(hit_genres), 'tags': weights['tags'] * len(hit_tags),
                     'rating': weights['rating'] * rating / 10,
                     'recency': weights['recency'] * ((year - low) / (high - low) if year and high > low else 0.0)}
            rows.append((idx, sum(parts.values()), parts, hit_genres + hit_tags))
        rows.sort(key=lambda r: (-r[1], *_tie(context, r[0])))
        top = rows[:limit]
        return Ranking([r[0] for r in top], [float(r[1]) for r in top], 'rule_scoring',
                       'Rule points: ' + ' + '.join(f'{name} ×{w:g}' for name, w in weights.items()),
                       {'weights': weights, 'candidates': len(rows),
                        'breakdown': {context.ids[r[0]]: {**{k: round(v, 3) for k, v in r[2].items()}, 'total': round(r[1], 3), 'matched': r[3]} for r in top}})


class HiddenGems:
    """Règle non personnalisée : très bien noté mais sous le seuil de popularité du catalogue."""

    def rank(self, context: Context, limit: int, parameters: dict) -> Ranking:
        min_rating = float(parameters.get('min_rating', 8.5))
        percentile = float(parameters.get('popularity_percentile', 50))
        if not context.item_meta or not context.popularity:
            return Popular().rank(context, limit, parameters)
        cutoff = float(np.percentile(np.asarray(context.popularity, dtype=float), percentile))
        rows = [(idx, _meta(context, idx)[2]) for idx in range(len(context.ids))
                if _meta(context, idx)[2] >= min_rating and context.popularity[idx] <= cutoff]
        rows.sort(key=lambda r: (-r[1], context.popularity[r[0]], context.ids[r[0]]))
        top = rows[:limit]
        return Ranking([r[0] for r in top], [float(r[1]) for r in top], 'hidden_gems',
                       f'Hidden gems: rating ≥ {min_rating:g} and popularity in the lowest {percentile:g}% of the catalogue',
                       {'min_rating': min_rating, 'popularity_percentile': percentile, 'popularity_cutoff': cutoff, 'candidates': len(rows)})
