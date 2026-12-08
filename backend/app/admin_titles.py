"""Admin: ajout / modification de titres anime-manga et de leur image de présentation (poster)."""
import hashlib
import os
import re
from pathlib import Path

from fastapi import Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from .db import Resource

UPLOAD_DIR = Path(os.getenv('UPLOAD_DIR', './uploads'))
MAX_POSTER_BYTES = 5 * 1024 * 1024
SAFE_NAME = re.compile(r'^[a-z0-9][a-z0-9._-]{0,150}$')
MEDIA = {'png': 'image/png', 'jpg': 'image/jpeg', 'webp': 'image/webp'}


def image_type(data: bytes) -> str | None:
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if data.startswith(b'\xff\xd8\xff'):
        return 'jpg'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'webp'
    return None


def slugify(text: str) -> str:
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')[:80] or 'title'


class TitleInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    title: str = Field(min_length=1, max_length=200)
    english_title: str = Field(default='', max_length=200)
    japanese_title: str = Field(default='', max_length=200)
    media_type: str = Field(default='anime', pattern='^(anime|manga)$')
    format: str = Field(default='TV', max_length=30)
    genres: list[str] = Field(default_factory=list, max_length=12)
    tags: list[str] = Field(default_factory=list, max_length=20)
    description: str = Field(default='', max_length=5000)
    score: float = Field(default=0, ge=0, le=10)
    members_count: int = Field(default=0, ge=0)
    release_year: int | None = Field(default=None, ge=1900, le=2100)
    status: str = Field(default='Finished', max_length=30)
    episodes: int | None = Field(default=None, ge=0, le=100000)
    chapters: int | None = Field(default=None, ge=0, le=100000)
    studio: str = Field(default='', max_length=200)
    poster_url: str = Field(default='', max_length=500)
    archived: bool = False

    @field_validator('poster_url')
    @classmethod
    def safe_url(cls, value):
        value = value.strip()
        if value and not re.match(r'^(https?://|/api/posters/)', value):
            raise ValueError('Image URL must start with http(s):// or be an uploaded poster')
        return value

    @field_validator('genres', 'tags')
    @classmethod
    def clean_list(cls, values):
        return [v.strip()[:60] for v in values if v.strip()]


def install_admin_titles(app, db_session, current_user, public_resource):
    def admin(user=Depends(current_user)):
        if user.role != 'admin':
            raise HTTPException(403, 'Administrator access required')
        return user

    def apply(row, data: TitleInput):
        row.title = data.title.strip()
        row.english_title = data.english_title.strip()
        row.japanese_title = data.japanese_title.strip()
        row.description = data.description
        row.media_type = data.media_type
        row.format = data.format or ('TV' if data.media_type == 'anime' else 'Manga')
        row.level = row.format
        row.kind = 'video' if data.media_type == 'anime' else 'file'
        row.topic = data.genres[0] if data.genres else data.media_type.title()
        row.genres = data.genres
        row.tags = data.tags
        row.score = data.score
        row.members_count = data.members_count
        row.release_year = data.release_year
        row.status = data.status
        row.episodes = data.episodes if data.media_type == 'anime' else None
        row.chapters = data.chapters if data.media_type == 'manga' else None
        row.studio = data.studio
        row.duration = float((row.episodes or 1) * 1440) if data.media_type == 'anime' else 0.0
        row.url = f'/{row.media_type}/{row.slug}'
        row.archived = data.archived
        if data.poster_url or not row.poster_url:
            row.poster_url = data.poster_url

    @app.get('/admin/titles')
    def list_titles(user=Depends(admin), db=Depends(db_session)):
        rows = db.scalars(select(Resource).where(Resource.slug.is_not(None)).order_by(Resource.title))
        return [public_resource(r) for r in rows]

    @app.post('/admin/titles', status_code=201)
    def create_title(data: TitleInput, user=Depends(admin), db=Depends(db_session)):
        base = slugify(data.english_title or data.title)
        slug, n = base, 2
        while db.get(Resource, slug) or db.scalar(select(Resource).where(Resource.slug == slug)):
            slug, n = f'{base}-{n}', n + 1
        row = Resource(id=slug, slug=slug, title='', description='', topic='', level='', kind='video', duration=0, url='', tags=[], genres=[])
        apply(row, data)
        db.add(row)
        db.commit()
        return public_resource(row)

    @app.put('/admin/titles/{id_}')
    def update_title(id_: str, data: TitleInput, user=Depends(admin), db=Depends(db_session)):
        row = db.get(Resource, id_)
        if not row:
            raise HTTPException(404, 'Title not found')
        apply(row, data)
        db.commit()
        return public_resource(row)

    @app.put('/admin/titles/{id_}/poster')
    async def upload_poster(id_: str, request: Request, user=Depends(admin), db=Depends(db_session)):
        row = db.get(Resource, id_)
        if not row:
            raise HTTPException(404, 'Title not found')
        data = await request.body()
        if len(data) > MAX_POSTER_BYTES:
            raise HTTPException(413, 'Image too large (5 MB maximum)')
        ext = image_type(data)
        if not ext:
            raise HTTPException(415, 'Only PNG, JPEG or WebP images are accepted')
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        name = f"{slugify(id_)}-{hashlib.sha256(data).hexdigest()[:10]}.{ext}"
        (UPLOAD_DIR / name).write_bytes(data)
        row.poster_url = f'/api/posters/{name}'
        db.commit()
        return public_resource(row)

    @app.get('/posters/{name}')
    def poster(name: str):
        path = UPLOAD_DIR / name
        if not SAFE_NAME.match(name) or not path.is_file():
            raise HTTPException(404, 'Image not found')
        return FileResponse(path, media_type=MEDIA.get(name.rsplit('.', 1)[-1], 'application/octet-stream'),
                            headers={'Cache-Control': 'public, max-age=86400', 'X-Content-Type-Options': 'nosniff'})
