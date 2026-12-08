from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class Context:
    ids: tuple[str, ...]
    documents: tuple[str, ...]
    profile: str
    popularity: tuple[int, ...]
    user_id: str = ''
    user_ratings: tuple[tuple[str, float], ...] = ()
    seed_item_ids: tuple[str, ...] = ()
    collaborative_ratings: tuple[tuple[str, str, float], ...] = ()
    # Métadonnées structurées pour la famille « Filters & Rules » (alignées sur `ids`) :
    # ((genres, tags, note, année, media_type), ...)
    item_meta: tuple = ()
    interests: tuple[str, ...] = ()
    seed_meta: tuple = ()  # ((genres, tags), ...) des titres de référence


@dataclass
class Ranking:
    indices: list[int]
    scores: list[float]
    effective_algorithm: str
    reason: str
    metadata: dict = field(default_factory=dict)


class Algorithm(Protocol):
    def rank(self, context: Context, limit: int, parameters: dict) -> Ranking: ...


class ModelUnavailable(RuntimeError):
    pass


def document(resource):
    """Only catalog metadata; never a media URL or participant identity."""
    genres = ' '.join(getattr(resource, 'genres', None) or [])
    tags = ' '.join(getattr(resource, 'tags', None) or [])
    parts = [
        resource.title, resource.title,
        getattr(resource, 'english_title', '') or '',
        resource.topic, genres, genres, tags,
        getattr(resource, 'media_type', '') or '',
        getattr(resource, 'format', '') or '',
        getattr(resource, 'studio', '') or '',
        resource.description,
    ]
    return ' '.join(part for part in parts if part)
