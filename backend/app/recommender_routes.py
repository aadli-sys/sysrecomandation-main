import hashlib
from datetime import timezone

from fastapi import Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select

from .db import AuthSession, Event, Feedback, Resource, User, now
from .moods import get_mood, list_moods
from .recommenders.base import ModelUnavailable
from .recommenders.registry import FAMILIES, REGISTRY, describe
from .recommenders.semantic import encoder
from .recommenders.service import recommend


class Preview(BaseModel):
    interests: list[str] = Field(default_factory=list, max_length=12)
    limit: int = Field(default=6, ge=1, le=20)
    parameters: dict = Field(default_factory=dict)

    @field_validator('interests')
    @classmethod
    def valid_interests(cls, values):
        if any(len(v) > 80 or not v.strip() for v in values):
            raise ValueError('Invalid interests')
        return values


class RecommendRequest(BaseModel):
    algorithm: str = 'tfidf'
    limit: int = Field(default=12, ge=1, le=30)
    interests: list[str] = Field(default_factory=list, max_length=20)
    favorites: list[str] = Field(default_factory=list, max_length=50)
    ratings: dict[str, float] = Field(default_factory=dict)
    media_type: str = ''
    parameters: dict = Field(default_factory=dict)


def install_recommenders(app, db_session, current_user, visible, public_resource):
    def admin(user=Depends(current_user)):
        if user.role != 'admin':
            raise HTTPException(403, 'Administrator access required')
        return user

    def optional_user(credentials: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)), db=Depends(db_session)):
        if not credentials:
            return None
        auth = db.get(AuthSession, hashlib.sha256(credentials.credentials.encode()).hexdigest())
        if not auth or auth.expires_at.replace(tzinfo=timezone.utc) <= now():
            return None
        return db.get(User, auth.user_id)

    def popularity_and_matrix(db, resources):
        event_counts = dict(db.execute(select(Event.resource_id, func.count(func.distinct(Event.user_id))).group_by(Event.resource_id)).all())
        counts = {r.id: event_counts.get(r.id, 0) + int((r.members_count or 0) // 1000) for r in resources}
        rows = []
        for uid, rid, rating, fav in db.execute(select(Feedback.user_id, Feedback.resource_id, Feedback.rating, Feedback.favorite)).all():
            if rating is not None:
                rows.append((uid, rid, float(rating)))
            elif fav:
                rows.append((uid, rid, 9.0))
        return counts, rows

    def execute(id_, resources, interests, limit, parameters, db, **kwargs):
        counts, collab_rows = popularity_and_matrix(db, resources)
        try:
            return recommend(id_, resources, interests, counts, limit, parameters, collaborative_ratings=collab_rows, **kwargs)
        except ModelUnavailable as error:
            raise HTTPException(503, str(error))
        except ValueError as error:
            raise HTTPException(422, str(error))

    def items_payload(result, ranked, explanation=None):
        explanations = result.pop('explanations', {})
        return [{**public_resource(r), 'match_score': score, 'reason': result['reason'],
                 'explanation': explanation(r) if explanation else explanations.get(r.id, result['reason'])} for r, score in ranked]

    def run(id_, interests, limit, parameters, db, *, media_type='', extra_filter=None, **kwargs):
        if id_ not in REGISTRY:
            raise HTTPException(404, 'Unknown algorithm')
        query = select(Resource).where(*visible())
        if media_type in ('anime', 'manga'):
            query = query.where(Resource.media_type == media_type)
        if extra_filter is not None:
            query = query.where(extra_filter)
        resources = list(db.scalars(query.limit(5001)))
        result = execute(id_, resources, interests, limit, parameters, db, **kwargs)
        ranked = result.pop('ranked')
        result['items'] = items_payload(result, ranked)
        return result

    @app.get('/algorithms')
    def available():
        return {'families': FAMILIES, 'algorithms': [describe(row) for row in REGISTRY.values()]}

    @app.get('/recommendations')
    def recommendations(algorithm: str = 'tfidf', limit: int = Query(12, ge=1, le=30), media_type: str = '', genres: str = '',
                        user=Depends(optional_user), db=Depends(db_session)):
        interests = [g.strip() for g in genres.split(',') if g.strip()] if genres else (user.interests if user else [])
        user_ratings, seed_items = {}, []
        if user:
            fb_rows = list(db.scalars(select(Feedback).where(Feedback.user_id == user.id)))
            for fb in fb_rows:
                if fb.rating is not None:
                    user_ratings[fb.resource_id] = float(fb.rating)
                elif fb.favorite:
                    user_ratings[fb.resource_id] = 9.0
            liked = [fb.resource_id for fb in fb_rows if fb.favorite or (fb.rating is not None and fb.rating >= 7.5)]
            if liked:
                seed_items = list(db.scalars(select(Resource).where(Resource.id.in_(liked), *visible())))
        return run(algorithm, interests, limit, {}, db, user_id=user.id if user else '', user_ratings=user_ratings,
                   seed_items=seed_items, media_type=media_type, exclude_ids=set(user_ratings))

    @app.post('/recommendations')
    def recommend_personalized(data: RecommendRequest, user=Depends(optional_user), db=Depends(db_session)):
        user_ratings = {str(k): max(1.0, min(10.0, float(v))) for k, v in data.ratings.items()}
        for fav in data.favorites:
            user_ratings.setdefault(fav, 9.0)
        liked = [rid for rid, val in user_ratings.items() if val >= 7.5]
        seed_items = list(db.scalars(select(Resource).where(Resource.id.in_(liked[:10]), *visible()))) if liked else []
        interests = list(dict.fromkeys(data.interests or (user.interests if user else [])))
        return run(data.algorithm, interests, data.limit, data.parameters, db, user_id=user.id if user else '',
                   user_ratings=user_ratings, seed_items=seed_items, media_type=data.media_type,
                   exclude_ids=set(data.favorites) | set(user_ratings))

    @app.get('/similar/{id_or_slug}')
    def similar_titles(id_or_slug: str, algorithm: str = 'tfidf', limit: int = Query(12, ge=1, le=30), media_type: str = '',
                       genre: str = '', min_rating: float = Query(0.0, ge=0.0, le=10.0), db=Depends(db_session)):
        if algorithm not in REGISTRY:
            raise HTTPException(404, 'Unknown algorithm')
        target = db.scalar(select(Resource).where(or_(Resource.id == id_or_slug, Resource.slug == id_or_slug), *visible()))
        if not target:
            raise HTTPException(404, 'Title not found')
        query = select(Resource).where(*visible(), Resource.id != target.id)
        if media_type in ('anime', 'manga'):
            query = query.where(Resource.media_type == media_type)
        if min_rating > 0:
            query = query.where(Resource.score >= min_rating)
        candidates = list(db.scalars(query.limit(5001)))
        if genre:
            low = genre.lower()
            candidates = [r for r in candidates if any(g.lower() == low for g in (r.genres or []))]
        result = execute(algorithm, [target, *candidates], [], limit, {}, db, seed_items=[target], exclude_ids={target.id})
        ranked = result.pop('ranked')
        return {'target': public_resource(target), **result, 'items': items_payload(result, ranked)}

    @app.get('/moods')
    def moods():
        return {'moods': list_moods()}

    @app.get('/moods/{mood_id}')
    def mood_recommendations(mood_id: str, algorithm: str = 'tfidf', media_type: str = '', limit: int = Query(12, ge=1, le=30), db=Depends(db_session)):
        if algorithm not in REGISTRY:
            raise HTTPException(404, 'Unknown algorithm')
        mood = get_mood(mood_id)
        if not mood:
            raise HTTPException(404, 'Unknown mood')
        query = select(Resource).where(*visible())
        if media_type in ('anime', 'manga'):
            query = query.where(Resource.media_type == media_type)
        if mood.get('year_max'):
            query = query.where(Resource.release_year <= mood['year_max'])
        mood_genres = {g.lower() for g in mood['genres']}
        mood_tags = {t.lower() for t in mood['tags']}
        matched = [r for r in db.scalars(query.limit(5001))
                   if ({g.lower() for g in (r.genres or [])} & mood_genres) or ({t.lower() for t in (r.tags or [])} & mood_tags)]
        result = execute(algorithm, matched, [*mood['genres'], *mood['tags']], limit, {}, db)
        ranked = result.pop('ranked')

        def why(r):
            hits = [g for g in (r.genres or []) if g.lower() in mood_genres][:2] or [t for t in (r.tags or []) if t.lower() in mood_tags][:2]
            return f"Mood '{mood['name']}' matched {', '.join(hits)}"

        return {'mood': mood, **result, 'items': items_payload(result, ranked, why)}

    @app.get('/rankings')
    def rankings(category: str = Query('top_rated', pattern='^(top_rated|most_popular|trending|by_genre|short_anime|movies)$'),
                 media_type: str = '', genre: str = '', limit: int = Query(24, ge=1, le=100), db=Depends(db_session)):
        query = select(Resource).where(*visible())
        if media_type in ('anime', 'manga'):
            query = query.where(Resource.media_type == media_type)
        items = list(db.scalars(query))
        if genre:
            low = genre.lower()
            items = [r for r in items if any(g.lower() == low for g in (r.genres or []))]
        by_score = lambda r: (-(r.score or 0), -(r.members_count or 0), r.title)
        if category == 'short_anime':
            items = [r for r in items if r.media_type == 'anime' and r.format != 'Movie' and r.episodes is not None and r.episodes <= 12]
            items.sort(key=by_score)
        elif category == 'movies':
            items = [r for r in items if r.format == 'Movie']
            items.sort(key=by_score)
        elif category == 'most_popular':
            items.sort(key=lambda r: (-(r.members_count or 0), -(r.score or 0), r.title))
        elif category == 'trending':
            items = [r for r in items if r.status in ('Airing', 'Publishing') or (r.release_year or 0) >= 2022]
            items.sort(key=lambda r: (-(r.release_year or 0), -(r.score or 0), -(r.members_count or 0)))
        else:
            items.sort(key=by_score)
        return {'category': category, 'media_type': media_type or 'all', 'genre': genre,
                'items': [{**public_resource(r), 'rank': i + 1} for i, r in enumerate(items[:limit])]}

    @app.get('/admin/algorithms')
    def catalogue(user=Depends(admin)):
        return {'families': FAMILIES, 'algorithms': [describe(row) for row in REGISTRY.values()]}

    @app.get('/admin/algorithms/{id_}')
    def detail(id_: str, user=Depends(admin)):
        if id_ not in REGISTRY:
            raise HTTPException(404, 'Unknown algorithm')
        return describe(REGISTRY[id_], include_source=True)

    @app.post('/admin/algorithms/{id_}/preview')
    def preview(id_: str, data: Preview, user=Depends(admin), db=Depends(db_session)):
        return run(id_, data.interests, data.limit, data.parameters, db)

    @app.post('/admin/semantic-model/prepare')
    def prepare(user=Depends(admin)):
        try:
            return encoder.prepare()
        except ModelUnavailable as error:
            raise HTTPException(503, str(error))

    @app.get('/admin/semantic-model')
    def model_status(user=Depends(admin)):
        return encoder.status()
