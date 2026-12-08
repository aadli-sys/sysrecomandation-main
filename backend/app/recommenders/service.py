from time import perf_counter

from .base import Context, document
from .popular import Popular
from .registry import REGISTRY


def normalize_parameters(id_, supplied, limit):
    spec = REGISTRY[id_]['parameters']
    if set(supplied) - set(spec):
        raise ValueError('Unsupported parameter for this algorithm')
    result = {}
    for key, rule in spec.items():
        value = supplied.get(key, rule['default'])
        if type(value) not in (int, float) or not rule['min'] <= value <= rule['max']:
            raise ValueError('Invalid parameter: ' + key)
        if key == 'candidate_pool' and (type(value) is not int or value < limit):
            raise ValueError('candidate_pool must be an integer >= K')
        result[key] = value
    return result


def _item_genres(item) -> set[str]:
    genres = set(getattr(item, 'genres', None) or [])
    topic = getattr(item, 'topic', '')
    if topic:
        genres.add(topic)
    return {g for g in genres if g}


def _build_explanation(item, score, eff_algo, seed_items, interests, meta):
    genres = list(getattr(item, 'genres', None) or [])
    tags = list(getattr(item, 'tags', None) or [])
    interest_set = {i.lower() for i in interests if i.strip()}

    if eff_algo == 'popular':
        members = getattr(item, 'members_count', 0) or 0
        if members:
            return f'Popular across AniMatch ({members:,} members) — add ratings or genres to personalize'
        return 'Ranked by overall community popularity'
    if eff_algo == 'genre_filter':
        hit = (meta.get('matched') or {}).get(item.id) or genres[:2]
        return f"Passes your filter: matches {', '.join(hit)} · ★ {getattr(item, 'score', 0):.1f}"
    if eff_algo == 'rule_scoring':
        b = (meta.get('breakdown') or {}).get(item.id)
        if b:
            return (f"Rule points {b['total']:.1f} = genres {b['genres']:.1f} + tags {b['tags']:.1f} + rating {b['rating']:.1f} "
                    f"+ recency {b['recency']:.1f} (matched {', '.join(b['matched'])})")
        return f'Scored by transparent rules ({score:.1f} points)'
    if eff_algo == 'hidden_gems':
        return f"Hidden gem: ★ {getattr(item, 'score', 0):.1f} but only {(getattr(item, 'members_count', 0) or 0):,} members"
    if eff_algo == 'matrix_factorization':
        part = (meta.get('breakdown') or {}).get(item.id)
        if part:
            return (f"Predicted {part['predicted']:.1f}/10 = average {part['mu']:.1f} {part['user_bias']:+.1f} (your bias) "
                    f"{part['item_bias']:+.1f} (title bias) {part['affinity']:+.1f} (latent affinity)")
        if seed_items:
            return f'Close to {seed_items[0].title} in the taste space learned from user ratings'
        return f'Ranked by learned latent factors (score {score:.2f})'
    if eff_algo in ('collaboratif_knn', 'item_knn'):
        neighbors = (meta.get('neighbors') or {}).get(item.id)
        overlaps = (meta.get('overlaps') or {}).get(item.id)
        if seed_items and overlaps:
            return f'Users who rated {seed_items[0].title} also rated this similarly ({overlaps} shared raters)'
        if eff_algo == 'item_knn':
            return f'Matches items you rated highly via Item-KNN ({neighbors or 1} correlated titles)'
        return f'Users with similar rating patterns rated this highly (predicted {score:.1f}/10 from {neighbors or 1} neighbors)'
    if eff_algo == 'hybrid_collab_content':
        c = (meta.get('content_scores') or {}).get(item.id, 0)
        k = (meta.get('collaborative_scores') or {}).get(item.id, 0)
        return f'Hybrid match: {int(c * 100)}% metadata similarity & {int(k * 100)}% peer rating signal'
    if seed_items:
        anchor = seed_items[0]
        shared_genres = [g for g in genres if g in _item_genres(anchor)]
        shared_tags = [t for t in tags if t in set(getattr(anchor, 'tags', None) or [])]
        overlap = shared_genres[:3] or shared_tags[:3]
        if overlap:
            return f"Recommended because it shares {', '.join(overlap)} with {anchor.title}"
        return f'Similar themes and synopsis to {anchor.title} (score {score:.2f})'
    matched = [g for g in genres + tags if g.lower() in interest_set]
    if matched:
        return f"Matches your preferred genres/tags ({', '.join(matched[:3])})"
    if 'mmr' in eff_algo:
        return f'Selected for relevance and catalog diversity via {eff_algo} (score {score:.2f})'
    if 'embeddings' in eff_algo:
        return f'Semantically close to your profile via local embeddings (score {score:.2f})'
    return f'Matched your interests via {eff_algo} (score {score:.2f})'


def recommend(id_, resources, interests, popularity, limit=6, parameters=None, *, user_id='', user_ratings=None,
              seed_items=None, collaborative_ratings=None, exclude_ids=None):
    if id_ not in REGISTRY:
        raise ValueError('Unknown algorithm')
    if len(resources) > 5000:
        raise ValueError('Pilot is limited to 5000 active items')

    exclude = set(exclude_ids or ())
    seed_list = list(seed_items or [])
    profile_parts = list(interests or []) + [document(s) for s in seed_list]
    profile_str = ' '.join(p for p in profile_parts if p).strip()

    raw_limit = min(len(resources), limit + len(exclude)) if resources else limit
    parameters = normalize_parameters(id_, parameters or {}, max(1, min(limit, len(resources))) if resources else limit)
    exec_params = dict(parameters)
    if 'candidate_pool' in exec_params and exec_params['candidate_pool'] < raw_limit:
        exec_params['candidate_pool'] = raw_limit

    resources = sorted(resources, key=lambda r: r.id)
    context = Context(
        ids=tuple(r.id for r in resources),
        documents=tuple(document(r) for r in resources),
        profile=profile_str,
        popularity=tuple(popularity.get(r.id, getattr(r, 'members_count', 0) or 0) for r in resources),
        user_id=user_id,
        user_ratings=tuple(sorted((str(k), float(v)) for k, v in (user_ratings or {}).items())),
        seed_item_ids=tuple(s.id for s in seed_list),
        collaborative_ratings=tuple(collaborative_ratings or ()),
        item_meta=tuple((tuple(getattr(r, 'genres', None) or ()), tuple(getattr(r, 'tags', None) or ()), float(getattr(r, 'score', 0) or 0),
                         int(getattr(r, 'release_year', 0) or 0), getattr(r, 'media_type', '') or '') for r in resources),
        interests=tuple(interests or ()),
        seed_meta=tuple((tuple(getattr(s, 'genres', None) or ()), tuple(getattr(s, 'tags', None) or ())) for s in seed_list),
    )

    start = perf_counter()
    ranking = REGISTRY[id_]['algorithm'].rank(context, raw_limit, exec_params) if resources else Popular().rank(context, limit, {})
    elapsed = round((perf_counter() - start) * 1000, 2)

    ranked = [(resources[i], score) for i, score in zip(ranking.indices, ranking.scores) if resources[i].id not in exclude][:limit]
    explanations = {r.id: _build_explanation(r, s, ranking.effective_algorithm, seed_list, interests or [], ranking.metadata) for r, s in ranked}
    return {
        'algorithm': id_,
        'effective_algorithm': ranking.effective_algorithm,
        'fallback': bool(resources) and ranking.effective_algorithm != id_,
        'version': REGISTRY[id_]['version'],
        'parameters': parameters,
        'profile_source': 'seed_item' if seed_list and not interests else 'user_preferences',
        'elapsed_ms': elapsed,
        'reason': ranking.reason,
        'metadata': ranking.metadata,
        'explanations': explanations,
        'ranked': ranked,
    }
