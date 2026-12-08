import json
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select

from app.data_policy import scheduled_purge
from app.db import AuthSession, Event, Feedback, IngestionRecord, LearningSession, Resource, User, now
from test_api import client, make_event


def promote(client):
    with client.app.state.sessions() as db:
        db.scalar(select(User).where(User.email == 'demo@example.com')).role = 'admin'
        db.commit()


def test_metrics_heatmap_export_and_quality(client):
    promote(client)
    session = client.post('/resources/cowboy-bebop/sessions').json()['session_id']
    with client.app.state.sessions() as db:
        db.get(Resource, 'cowboy-bebop').duration = 120
        db.add(User(id='second', email='second@example.com', password_hash='unused', interests=[]))
        db.flush()
        db.add(LearningSession(id='second-session', user_id='second', resource_id='cowboy-bebop'))
        db.commit()
    events = [
        make_event(session, 0, 30, payload={'from_seconds': 0, 'to_seconds': 30, 'note': 'demo@example.com'}),
        make_event(session, 30, 90, event_type='seek', sequence=2),
        make_event(session, 90, 120, sequence=3),
        make_event(session, 120, 100, event_type='seek', sequence=4),
        make_event(session, 100, 120, sequence=5),
    ]
    assert client.post('/events/batch', json={'events': events}).status_code == 200
    client.post('/events/batch', json={'events': events})
    client.post('/events/batch', json={'events': [make_event(session, 0, 700)]})
    overview = client.get('/admin/analytics').json()
    video = next(v for v in overview['videos'] if v['resource_id'] == 'cowboy-bebop')
    assert video['opens'] >= 2 and video['learners'] >= 2
    assert video['replayed_seconds'] == 20
    assert (video['backward_seeks'], video['forward_seeks']) == (1, 1)
    assert overview['quality']['accepted'] == 5
    assert overview['quality']['duplicate'] == 5
    assert overview['quality']['rejected'] == 1
    bins = client.get('/admin/analytics/videos/cowboy-bebop').json()['bins']
    assert bins[0]['viewed_learners'] >= 1
    assert bins[3]['skipped_learners'] == 1
    assert bins[10]['replayed_learners'] == 1
    assert len(client.get('/admin/analytics/learners').json()) >= 1
    encoded = json.dumps(client.get('/admin/exports').json())
    for forbidden in ('demo@example.com', 'password', 'note', session, events[0]['event_id']):
        assert forbidden not in encoded


def test_permissions(client):
    for path in ('/admin/analytics', '/admin/analytics/videos/cowboy-bebop', '/admin/analytics/learners', '/admin/exports', '/admin/data-policy', '/admin/data-policy/preview', '/admin/participants'):
        assert client.get(path).status_code == 403
    assert client.put('/admin/data-policy', json={'retention_days': 1, 'enabled': True}).status_code == 403
    assert client.post('/admin/data-policy/purge').status_code == 403
    assert client.delete('/admin/participants/unknown').status_code == 403
    promote(client)
    assert client.get('/admin/data-policy').json() == {'retention_days': 90, 'enabled': False}
    assert client.put('/admin/data-policy', json={'retention_days': 0, 'enabled': True}).status_code == 422
    assert client.get('/admin/analytics?days=0').status_code == 422


def test_purge_uses_received_time_and_preserves_recent_sessions(client):
    promote(client)
    old = now() - timedelta(days=10)
    user_id = client.get('/me').json()['id']
    with client.app.state.sessions() as db:
        db.add_all([
            LearningSession(id='old-session', user_id=user_id, resource_id='cowboy-bebop', created_at=old),
            LearningSession(id='active-session', user_id=user_id, resource_id='cowboy-bebop', created_at=old),
        ])
        db.flush()
        for session, received in [('old-session', old), ('active-session', now())]:
            db.add(Event(event_id=str(uuid4()), user_id=user_id, session_id=session, resource_id='cowboy-bebop', sequence=1, event_type='play', position_seconds=0, payload={}, occurred_at=old, received_at=received))
        db.add(IngestionRecord(user_id=user_id, received_at=old, accepted=1, duplicate=0, rejected=0))
        db.add(Feedback(user_id=user_id, resource_id='cowboy-bebop', useful=True, favorite=True, updated_at=old))
        db.commit()
    assert client.put('/admin/data-policy', json={'retention_days': 7, 'enabled': False}).status_code == 200
    preview = client.get('/admin/data-policy/preview').json()['counts']
    assert preview['interaction_events'] == 1
    assert preview['learning_sessions'] == 1
    assert preview['feedback'] >= 1
    scheduled_purge(client.app.state.sessions)
    client.put('/admin/data-policy', json={'retention_days': 7, 'enabled': True})
    scheduled_purge(client.app.state.sessions)
    with client.app.state.sessions() as db:
        assert db.get(LearningSession, 'old-session') is None
        assert db.get(LearningSession, 'active-session') is not None


def test_participant_deletion_revokes_and_removes_data(client):
    promote(client)
    own_id = client.get('/me').json()['id']
    assert client.delete('/admin/participants/' + own_id).status_code == 403
    data = {'email': 'delete@example.com', 'password': 'long-delete-password'}
    participant = client.post('/admin/learners', json=data).json()
    admin_auth = client.headers['Authorization']
    token = client.post('/auth/login', json=data).json()['access_token']
    client.headers['Authorization'] = 'Bearer ' + token
    session = client.post('/resources/cowboy-bebop/sessions').json()['session_id']
    client.post('/events/batch', json={'events': [make_event(session)]})
    client.put('/resources/cowboy-bebop/feedback', json={'favorite': True})
    client.headers['Authorization'] = admin_auth
    assert client.delete('/admin/participants/' + participant['id']).json()['deleted']
    with client.app.state.sessions() as db:
        for model in (Event, Feedback, IngestionRecord, LearningSession, AuthSession):
            assert not list(db.scalars(select(model).where(model.user_id == participant['id'])))
        assert db.get(User, participant['id']) is None
    client.headers['Authorization'] = 'Bearer ' + token
    assert client.get('/me').status_code == 401
