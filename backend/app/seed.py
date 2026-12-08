import os
import uuid

from pwdlib import PasswordHash
from sqlalchemy import select

from .catalog_data import CATALOG, SAMPLE_USERS
from .db import Event, Feedback, LearningSession, Resource, User, now


def seed(db):
    email, password = os.getenv('DEMO_EMAIL'), os.getenv('DEMO_PASSWORD')
    if email and password and not db.scalar(select(User).where(User.email == email.lower())):
        if len(password) < 12:
            raise ValueError('DEMO_PASSWORD must contain at least 12 characters')
        db.add(User(id=str(uuid.uuid4()), email=email.lower(), password_hash=PasswordHash.recommended().hash(password),
                    interests=['Sci-Fi', 'Psychological', 'Action']))

    for item in CATALOG:
        if db.get(Resource, item['id']):
            continue
        db.add(Resource(
            id=item['id'], title=item['title'], description=item['description'],
            topic=item['genres'][0], level=item['format'],
            kind='video' if item['media_type'] == 'anime' else 'file',
            duration=float((item['episodes'] or 1) * 1440) if item['media_type'] == 'anime' else 0.0,
            url=f"/{item['media_type']}/{item['slug']}", tags=item['tags'], slug=item['slug'],
            media_type=item['media_type'], format=item['format'], english_title=item['english_title'],
            japanese_title=item['japanese_title'], genres=item['genres'], score=item['score'],
            members_count=item['members_count'], release_year=item['release_year'], status=item['status'],
            episodes=item['episodes'], chapters=item['chapters'], studio=item['studio'], poster_url='',
        ))
    db.flush()

    # Profils collaboratifs d'exemple : User-KNN / Item-KNN fonctionnent dès le premier démarrage.
    dummy_hash = PasswordHash.recommended().hash('animatch-sample-profile-unused')
    for sample_email, interests, ratings in SAMPLE_USERS:
        user = db.scalar(select(User).where(User.email == sample_email))
        if not user:
            user = User(id='sample-' + sample_email.split('@')[0], email=sample_email, password_hash=dummy_hash, interests=interests, role='learner')
            db.add(user)
            db.flush()
        for res_id, value in ratings.items():
            if not db.get(Resource, res_id):
                continue
            if not db.scalar(select(Feedback).where(Feedback.user_id == user.id, Feedback.resource_id == res_id)):
                db.add(Feedback(user_id=user.id, resource_id=res_id, useful=value >= 7.0, favorite=value >= 9.0, rating=value,
                                watchlist_status='completed', progress=0, updated_at=now()))
            sess_id = f'seed-sess-{user.id}-{res_id}'
            if not db.get(LearningSession, sess_id):
                db.add(LearningSession(id=sess_id, user_id=user.id, resource_id=res_id))
                db.flush()
                db.add(Event(event_id=f'seed-evt-{user.id}-{res_id}', user_id=user.id, resource_id=res_id, session_id=sess_id,
                             sequence=1, event_type='play', occurred_at=now(), position_seconds=0, payload={}))
    db.commit()

    admin_email, admin_password = os.getenv('ADMIN_EMAIL'), os.getenv('ADMIN_PASSWORD')
    if admin_email and admin_password:
        if len(admin_password) < 12:
            raise ValueError('ADMIN_PASSWORD must contain at least 12 characters')
        admin = db.scalar(select(User).where(User.email == admin_email.lower()))
        if not admin:
            admin = User(id=str(uuid.uuid4()), email=admin_email.lower(), password_hash=PasswordHash.recommended().hash(admin_password), interests=[], role='admin')
            db.add(admin)
        admin.role = 'admin'
        db.commit()
