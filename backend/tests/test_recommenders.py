from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import Course, Resource, User
from app.recommenders import semantic
from app.recommenders.base import ModelUnavailable
from app.recommenders.mmr import select_mmr
from app.recommenders.registry import REGISTRY
from app.recommenders.service import recommend
from test_api import client


def resources():
    return [
        SimpleNamespace(id='a', title='Cyberpunk Edgerunners', topic='Sci-Fi', tags=['cyberpunk'], description='Action sci-fi anime'),
        SimpleNamespace(id='b', title='Cyberpunk Edgerunners OVA', topic='Sci-Fi', tags=['cyberpunk'], description='Action sci-fi anime'),
        SimpleNamespace(id='c', title='Bocchi the Rock', topic='Music', tags=['band'], description='Comedy slice of life music'),
    ]


@pytest.fixture
def fake_encoder(monkeypatch):
    def encode(texts):
        vectors = []
        for text in texts:
            low = text.lower()
            vector = np.array([1.0 if ('cyberpunk' in low or 'sci-fi' in low) else 0.0, 1.0 if ('music' in low or 'band' in low) else 0.0, .05])
            vectors.append(vector / np.linalg.norm(vector))
        return np.asarray(vectors, dtype=np.float32)

    semantic.semantic_index.cache_clear()
    monkeypatch.setattr(semantic.encoder, 'encode', encode)
    yield
    semantic.semantic_index.cache_clear()


def test_mmr_diversifies_and_lambda_one_preserves_relevance():
    ids = ('a', 'b', 'c')
    scores = np.array([1.0, .99, .8])
    matrix = np.array([[1, 1, 0], [1, 1, 0], [0, 0, 1]])
    similarity = lambda candidates, selected: matrix[np.ix_(candidates, selected)]
    assert select_mmr(ids, scores, similarity, 2, 1, 3)[0] == [0, 1]
    assert select_mmr(ids, scores, similarity, 2, .3, 3)[0] == [0, 2]
    assert select_mmr(ids, scores, similarity, 20, .3, 3)[0] == [0, 2, 1]


def test_tfidf_rankings_cache_invalidation_and_no_signal():
    data = resources()
    result = recommend('tfidf', data, ['cyberpunk'], {}, 2)
    assert [r.id for r, _ in result['ranked']] == ['a', 'b']
    assert result['ranked'][0][1] > 0
    result = recommend('tfidf', data, ['unknownvocabxyz'], {'c': 5}, 2)
    assert result['fallback'] and result['effective_algorithm'] == 'popular'
    assert result['ranked'][0][0].id == 'c'
    data[2].title = 'Cyberpunk cyberpunk'
    data[2].topic = 'cyberpunk'
    data[2].tags = ['cyberpunk']
    data[2].description = 'cyberpunk'
    assert recommend('tfidf', data, ['cyberpunk'], {}, 2)['ranked'][0][0].id == 'c'


@pytest.mark.parametrize('id_', ['tfidf', 'tfidf_mmr', 'embeddings', 'embeddings_mmr', 'hybrid_content_mmr', 'collaboratif_knn', 'item_knn', 'matrix_factorization', 'genre_filter', 'rule_scoring', 'hybrid_collab_content'])
def test_algorithms_empty_profile_and_empty_catalogue(id_):
    result = recommend(id_, resources(), [], {'c': 2}, 6)
    assert result['effective_algorithm'] == 'popular'
    assert result['fallback']
    assert result['ranked'][0][0].id == 'c'
    assert recommend(id_, [], ['band'], {}, 6)['ranked'] == []


def test_collaborative_user_and_item_knn():
    data = resources()
    collab = [('u1', 'a', 9.0), ('u1', 'b', 8.0), ('u1', 'c', 3.0), ('u2', 'a', 9.5), ('u2', 'b', 8.5), ('u2', 'c', 4.0)]
    pop = {'a': 10, 'b': 10, 'c': 10}
    params = {'k': 2, 'lambda': 2.0, 'n_min': 1}
    res_user = recommend('collaboratif_knn', data, [], pop, 2, params, user_id='active', user_ratings={'a': 9.0, 'c': 3.0}, collaborative_ratings=collab)
    assert res_user['effective_algorithm'] == 'collaboratif_knn'
    assert res_user['ranked'][0][0].id == 'b'
    res_item = recommend('item_knn', data, [], pop, 2, params, user_id='active', user_ratings={'a': 9.0}, collaborative_ratings=collab)
    assert res_item['effective_algorithm'] == 'item_knn'
    assert res_item['ranked'][0][0].id == 'b'
    res_hybrid = recommend('hybrid_collab_content', data, ['cyberpunk'], pop, 2, params, user_id='active', user_ratings={'a': 9.0, 'c': 3.0}, collaborative_ratings=collab)
    assert res_hybrid['effective_algorithm'] == 'hybrid_collab_content'
    assert res_hybrid['ranked'][0][0].id == 'b'


def test_matrix_factorization_personalized_similar_and_fallback():
    data = resources()
    collab = [('u1', 'a', 9.0), ('u1', 'b', 8.0), ('u1', 'c', 3.0), ('u2', 'a', 9.5), ('u2', 'b', 8.5), ('u2', 'c', 4.0),
              ('u3', 'a', 8.0), ('u3', 'b', 8.5), ('u3', 'c', 2.0)]
    pop = {'a': 10, 'b': 10, 'c': 10}
    params = {'k': 2, 'eta': 0.02, 'lambda': 0.03, 'epochs': 100}
    first = recommend('matrix_factorization', data, [], pop, 3, params, user_id='active', user_ratings={'a': 9.0, 'c': 2.0}, collaborative_ratings=collab)
    again = recommend('matrix_factorization', data, [], pop, 3, params, user_id='active', user_ratings={'a': 9.0, 'c': 2.0}, collaborative_ratings=collab)
    assert first['effective_algorithm'] == 'matrix_factorization' and not first['fallback']
    assert [(r.id, s) for r, s in first['ranked']] == [(r.id, s) for r, s in again['ranked']]
    assert first['metadata']['mode'] == 'personalized'
    top = first['ranked'][0][0].id
    assert 'latent affinity' in first['explanations'][top]
    ranking = {r.id: s for r, s in first['ranked']}
    assert ranking['b'] > ranking['c']
    similar = recommend('matrix_factorization', data, [], pop, 2, params, seed_items=[data[0]], collaborative_ratings=collab, exclude_ids={'a'})
    assert similar['effective_algorithm'] == 'matrix_factorization' and similar['metadata']['mode'] == 'item_similarity'
    assert similar['ranked'][0][0].id == 'b'
    anonymous = recommend('matrix_factorization', data, [], {'c': 5}, 2, params, collaborative_ratings=collab)
    assert anonymous['effective_algorithm'] == 'popular' and anonymous['fallback']


def catalogue():
    def item(id_, genres, tags, score, year, members):
        return SimpleNamespace(id=id_, title=id_.title(), topic=genres[0], genres=genres, tags=tags, score=score, release_year=year,
                               members_count=members, description='', media_type='anime')
    return [
        item('dark-hit', ['Action', 'Drama'], ['dark', 'epic'], 9.0, 2020, 3_000_000),
        item('dark-gem', ['Action', 'Drama'], ['dark'], 8.8, 2010, 90_000),
        item('action-ok', ['Action'], ['fast-paced'], 7.0, 2024, 500_000),
        item('romance', ['Romance'], ['school'], 8.9, 2018, 40_000),
        item('comedy', ['Comedy'], ['wholesome'], 6.0, 2005, 2_000_000),
    ]


def test_filters_and_rules_family():
    data = catalogue()
    pop = {r.id: r.members_count // 1000 for r in data}

    flt = recommend('genre_filter', data, ['Action', 'Drama'], pop, 5, {'min_matches': 1, 'min_rating': 0})
    assert flt['effective_algorithm'] == 'genre_filter' and not flt['fallback']
    assert [r.id for r, _ in flt['ranked']] == ['dark-hit', 'dark-gem', 'action-ok']
    strict = recommend('genre_filter', data, ['Action', 'Drama'], pop, 5, {'min_matches': 2, 'min_rating': 8.9})
    assert [r.id for r, _ in strict['ranked']] == ['dark-hit']
    assert 'matches' in flt['explanations']['dark-hit']
    assert recommend('genre_filter', data, ['Western'], pop, 5, {})['fallback']
    nothing = recommend('genre_filter', data, ['Comedy'], pop, 5, {'min_rating': 9})
    assert nothing['ranked'] == [] and not nothing['fallback']

    rules = recommend('rule_scoring', data, ['Action', 'Drama', 'dark'], pop, 5, {})
    assert rules['effective_algorithm'] == 'rule_scoring'
    assert [r.id for r, _ in rules['ranked']][:2] == ['dark-hit', 'dark-gem']
    assert 'Rule points' in rules['explanations']['dark-hit']
    assert 'comedy' not in [r.id for r, _ in rules['ranked']]
    heavy_rating = recommend('rule_scoring', data, ['Action', 'Romance'], pop, 5, {'genre_weight': 0, 'tag_weight': 0, 'rating_weight': 10, 'recency_weight': 0})
    assert [r.id for r, _ in heavy_rating['ranked']][0] == 'dark-hit'
    seeded = recommend('rule_scoring', data, [], pop, 5, seed_items=[data[0]], exclude_ids={'dark-hit'})
    assert seeded['ranked'][0][0].id == 'dark-gem'
    assert recommend('rule_scoring', data, [], pop, 5)['fallback']

    gems = recommend('hidden_gems', data, [], pop, 5, {'min_rating': 8.5, 'popularity_percentile': 50})
    assert [r.id for r, _ in gems['ranked']] == ['romance', 'dark-gem'] or [r.id for r, _ in gems['ranked']] == ['dark-gem', 'romance']
    assert 'dark-hit' not in [r.id for r, _ in gems['ranked']]
    assert 'Hidden gem' in gems['explanations'][gems['ranked'][0][0].id]


def test_semantic_and_hybrid_limits(fake_encoder):
    data = resources()
    lexical = recommend('tfidf', data, ['cyberpunk'], {}, 3)
    embedded = recommend('embeddings', data, ['cyberpunk'], {}, 3)
    assert embedded['effective_algorithm'] == 'embeddings'
    assert embedded['ranked'][0][0].id == 'a'
    semantic_mmr = recommend('embeddings_mmr', data, ['cyberpunk'], {}, 2, {'lambda': .2, 'candidate_pool': 3})
    assert [r.id for r, _ in semantic_mmr['ranked']] == ['a', 'c']
    for alpha, reference in [(1, lexical), (0, embedded)]:
        hybrid = recommend('hybrid_content_mmr', data, ['cyberpunk'], {}, 3, {'alpha': alpha, 'lambda': 1, 'candidate_pool': 3})
        assert [r.id for r, _ in hybrid['ranked']] == [r.id for r, _ in reference['ranked']]
        assert [s for _, s in hybrid['ranked']] == pytest.approx([s for _, s in reference['ranked']])


def test_model_missing_is_not_silently_replaced(monkeypatch):
    semantic.semantic_index.cache_clear()

    def missing(texts):
        raise ModelUnavailable('Model missing')

    monkeypatch.setattr(semantic.encoder, 'encode', missing)
    for id_ in ['embeddings', 'embeddings_mmr', 'hybrid_content_mmr']:
        with pytest.raises(ModelUnavailable):
            recommend(id_, resources(), ['cyberpunk'], {}, 2)


def test_public_personalized_and_similar_routes(client, fake_encoder):
    anon = TestClient(client.app)
    res = anon.post('/recommendations', json={
        'algorithm': 'collaboratif_knn', 'interests': ['Action', 'Dark'], 'favorites': ['cowboy-bebop'],
        'ratings': {'cowboy-bebop': 9.5, 'steins-gate': 9.0}, 'limit': 6})
    assert res.status_code == 200
    body = res.json()
    assert body['effective_algorithm'] == 'collaboratif_knn'
    assert len(body['items']) == 6
    assert all('explanation' in item for item in body['items'])
    sim = anon.get('/similar/cowboy-bebop?algorithm=tfidf&limit=5')
    assert sim.status_code == 200
    ids = [i['id'] for i in sim.json()['items']]
    assert 'cowboy-bebop' not in ids and len(ids) == 5
    collab = anon.get('/similar/cowboy-bebop?algorithm=collaboratif_knn&limit=5').json()
    assert collab['effective_algorithm'] == 'collaboratif_knn' and 'cowboy-bebop' not in [i['id'] for i in collab['items']]


def test_admin_catalogue_sources_parameters_and_permissions(client, fake_encoder):
    catalogue = client.get('/algorithms').json()
    assert len([a for a in catalogue['algorithms'] if a['family'] == 'content']) == 5
    assert not any('sources' in a for a in catalogue['algorithms'])
    assert client.get('/admin/algorithms').status_code == 403
    assert client.get('/admin/algorithms/tfidf').status_code == 403
    assert client.post('/admin/semantic-model/prepare').status_code == 403
    with client.app.state.sessions() as db:
        db.scalar(select(User).where(User.email == 'demo@example.com')).role = 'admin'
        db.commit()
    families = client.get('/admin/algorithms').json()['families']
    assert {f['id'] for f in families} == {'content', 'collaborative', 'filtering', 'hybrid', 'baselines'}
    for id_ in ['tfidf', 'tfidf_mmr', 'embeddings', 'embeddings_mmr', 'hybrid_content_mmr', 'collaboratif_knn', 'item_knn', 'matrix_factorization', 'genre_filter', 'rule_scoring', 'hidden_gems', 'hybrid_collab_content']:
        detail = client.get('/admin/algorithms/' + id_).json()
        assert detail['formula'] and detail['steps'] and detail['limitations']
        result = client.post('/admin/algorithms/' + id_ + '/preview', json={'interests': ['sci-fi'], 'limit': 2})
        assert result.status_code == 200
        assert result.json()['algorithm'] == id_
        assert len(result.json()['items']) == 2
    assert client.post('/admin/algorithms/tfidf/preview', json={'parameters': {'lambda': .5}}).status_code == 422
    assert client.post('/admin/algorithms/tfidf_mmr/preview', json={'limit': 6, 'parameters': {'candidate_pool': 2}}).status_code == 422
    assert client.post('/admin/algorithms/tfidf_mmr/preview', json={'parameters': {'lambda': 2}}).status_code == 422
    assert client.get('/admin/algorithms/unknown').status_code == 404
    assert client.get('/recommendations?algorithm=unknown').status_code == 404
    assert client.get('/recommendations?algorithm=tfidf&limit=0').status_code == 422


def test_archived_and_unpublished_content_not_recommended(client, fake_encoder):
    with client.app.state.sessions() as db:
        db.add(Course(id='hidden', title='Archive', description='', archived=True))
        db.flush()
        for row in db.scalars(select(Resource)):
            if row.id != 'cowboy-bebop':
                row.archived = True
        db.add(Resource(id='draft', title='Draft', description='', topic='test', level='test', kind='file', duration=0, url='', tags=[]))
        db.commit()
    client.patch('/me/profile', json={'interests': ['sci-fi']})
    for id_ in REGISTRY:
        response = client.get('/recommendations?algorithm=' + id_)
        assert response.status_code == 200
        assert [item['id'] for item in response.json()['items']] == ['cowboy-bebop']
