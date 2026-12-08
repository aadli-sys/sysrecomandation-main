from pathlib import Path

from .collaboratifs import CollaboratifKNN
from .embeddings import Embeddings
from .embeddings_mmr import EmbeddingsMMR
from .hybrid_collab_content import HybridCollabContent
from .hybrid_content_mmr import HybridContentMMR
from .legacy import LegacyContent
from .matrix_factorization import MatrixFactorization
from .popular import Popular
from .rules import GenreFilter, HiddenGems, RuleScoring
from .semantic import encoder
from .tfidf import Tfidf
from .tfidf_mmr import TfidfMMR

FAMILIES = [
    {'id': 'content', 'name': 'Content-Based', 'description': 'Compare your preferred genres and liked titles to catalog metadata.'},
    {'id': 'collaborative', 'name': 'Collaborative', 'description': 'User-KNN, Item-KNN (Pearson) and biased matrix factorization (latent factors learned by SGD).'},
    {'id': 'filtering', 'name': 'Filters & Rules', 'description': 'Explicit, explainable rules: genre filters, weighted point scoring, hidden gems. No learning involved.'},
    {'id': 'hybrid', 'name': 'Hybrid', 'description': 'Combine content-based and collaborative filtering signals.'},
    {'id': 'baselines', 'name': 'Baselines', 'description': 'Simple reference methods preserved for comparison.'},
]

MMR = {
    'lambda': {'default': .7, 'min': 0, 'max': 1, 'label': 'λ MMR', 'help': '1 favors relevance; lower values penalize redundancy more strongly.'},
    'candidate_pool': {'default': 50, 'min': 1, 'max': 200, 'label': 'MMR Candidates', 'help': 'MMR selects from the top candidates; must be at least K.'},
}
MF_PARAMS = {
    'k': {'default': 2, 'min': 1, 'max': 20, 'label': 'k latent factors', 'help': 'Size of the user and title vectors. Larger = more capacity, more overfitting risk.'},
    'eta': {'default': 0.02, 'min': 0.001, 'max': 0.2, 'label': 'η learning rate', 'help': 'SGD step size.'},
    'lambda': {'default': 0.03, 'min': 0, 'max': 1, 'label': 'λ regularization', 'help': 'Penalizes large vectors and biases to limit overfitting.'},
    'epochs': {'default': 200, 'min': 10, 'max': 500, 'label': 'Epochs', 'help': 'Full passes over all observed ratings.'},
}

KNN_PARAMS = {
    'k': {'default': 5, 'min': 1, 'max': 50, 'label': 'k neighbors', 'help': 'Number of nearest neighbors used to predict scores.'},
    'lambda': {'default': 2.0, 'min': 0.5, 'max': 20, 'label': 'λ shrinkage', 'help': 'Dampens similarity when shared rated items are few.'},
    'n_min': {'default': 1, 'min': 1, 'max': 10, 'label': 'Min overlap', 'help': 'Minimum shared rated items required between neighbors.'},
}


def entry(id_, name, algorithm, summary, steps, formula, limitations, parameters=None, semantic=False, family='content'):
    return {'id': id_, 'name': name, 'algorithm': algorithm, 'summary': summary, 'steps': steps, 'formula': formula,
            'limitations': limitations, 'parameters': parameters or {}, 'semantic': semantic, 'family': family, 'version': '1.0.0'}


ENTRIES = [
    entry('tfidf', 'TF-IDF + Cosine', Tfidf(),
          'Lexical baseline weighting distinctive genres, titles, studios, tags, and synopsis terms.',
          ['Build a catalog document per title (title twice, English title, genres twice, tags, format, studio, synopsis).',
           'Fit TF-IDF on the active catalog (unigrams + bigrams, sublinear TF, L2).',
           'Transform your liked titles and preferred genres into the same vector space.',
           'Rank by cosine similarity with deterministic tie-breaking.'],
          'score(u, i) = cosine(TF-IDF(profile), TF-IDF(title))',
          ['Cannot match synonyms without shared tokens.', 'Falls back to popularity when the profile has no signal.']),
    entry('collaboratif_knn', 'Collaborative User-KNN', CollaboratifKNN(mode='user'),
          'User-based collaborative filtering using Pearson correlation with intersection-size shrinkage.',
          ['Construct the Users × Titles rating matrix.', 'Compute centered Pearson correlation between the active user and peers on co-rated titles.',
           'Apply shrinkage: sim × min(|overlap|, λ) / λ.', 'Aggregate the top k positively correlated neighbors to predict scores.'],
          'pred(u, i) = mean_u + Σ(sim(u, v) × (r_v,i - mean_v)) / Σ|sim(u, v)|',
          ['Requires rating overlap with existing user profiles.', 'Falls back to popularity when no rated items overlap.'],
          KNN_PARAMS, family='collaborative'),
    entry('item_knn', 'Collaborative Item-KNN', CollaboratifKNN(mode='item'),
          'Item-based collaborative filtering measuring rating correlation between anime and manga.',
          ['Construct the Users × Titles rating matrix.', 'Compute Pearson correlation with shrinkage between candidate titles and titles you rated.',
           'Weight your personal ratings by the top k most correlated items.'],
          'pred(u, i) = Σ(sim(i, j) × r_u,j) / Σ|sim(i, j)|',
          ['Requires shared raters between pairs of titles.', 'Falls back to popularity on cold-start items.'],
          KNN_PARAMS, family='collaborative'),
    entry('matrix_factorization', 'Matrix Factorization (biased SGD)', MatrixFactorization(),
          'Learns hidden taste factors for every user and title from observed ratings, plus average and bias terms.',
          ['Build the Users × Titles rating matrix from the ratings of all users and the active user (unknown cells stay unknown, never zero).',
           'Hold out one rating per user to report a validation RMSE.',
           'For every observed rating compute e = r − (μ + b_u + b_i + p_u·q_i) and update b_u, b_i, p_u, q_i by SGD with regularization λ.',
           'Predict every unrated title with the learned parameters and rank by predicted score.',
           'For "titles like X" use the cosine similarity between learned title vectors.'],
          'r̂(u, i) = μ + b_u + b_i + p_uᵀ q_i   ;   L = ½ Σ [ e² + λ(‖p_u‖² + ‖q_i‖² + b_u² + b_i²) ]',
          ['Needs enough ratings: with few raters the ranking mostly reflects title biases.', 'Latent axes have no fixed meaning (not "genres").',
           'A user with no ratings gets the popularity fallback, never a random vector.', 'Predicting a rating well is not the same as ranking well.'],
          MF_PARAMS, family='collaborative'),
    entry('hybrid_collab_content', 'Hybrid (Content + Collaborative)', HybridCollabContent(),
          'Blends TF-IDF content similarity with User-KNN collaborative predictions.',
          ['Compute normalized TF-IDF content relevance scores.', 'Compute normalized User-KNN rating predictions.', 'Blend both signals with weight α (default 0.5).'],
          'score(u, i) = α × norm(TF-IDF) + (1 − α) × norm(User-KNN)',
          ['Drops back to a single signal if either genres or ratings are missing.'],
          {'alpha': {'default': .5, 'min': 0, 'max': 1, 'label': 'α content weight', 'help': '1 = content only; 0 = collaborative only.'}, **KNN_PARAMS},
          family='hybrid'),
    entry('tfidf_mmr', 'TF-IDF + MMR', TfidfMMR(),
          'Diversifies top TF-IDF matches so one franchise or subgenre does not dominate.',
          ['Compute TF-IDF relevance scores.', 'Select the top candidate_pool items.', 'Iteratively pick the item maximizing λ × relevance − (1 − λ) × max similarity to picked items.'],
          'MMR(i) = λ × relevance(i) − (1 − λ) × max_j∈S similarity(i, j)',
          ['MMR is a re-ranking step, not a standalone encoder.', 'Lower λ trades relevance for variety.'], MMR),
    entry('embeddings', 'Sentence Transformers + Cosine', Embeddings(),
          'Local multilingual semantic embeddings capturing thematic similarity even without exact keywords.',
          ['Prepare the multilingual SentenceTransformer model locally on the server.', 'Encode and cache catalog metadata vectors.',
           'Encode the user profile or seed title and rank by positive cosine similarity.'],
          'score(u, i) = max(0, cosine(embedding(profile), embedding(title)))',
          ['Requires local semantic dependencies to be prepared.', 'Input texts are truncated to the model token limit.'], semantic=True),
    entry('embeddings_mmr', 'Sentence Transformers + MMR', EmbeddingsMMR(),
          'Pairs semantic similarity with Maximal Marginal Relevance diversification.',
          ['Compute semantic cosine scores.', 'Filter to candidate_pool top items.', 'Apply MMR using semantic pairwise similarities.'],
          'MMR(i) = λ × cos(profile, i) − (1 − λ) × max_j∈S cos(i, j)', ['Same model constraints as Sentence Transformers + Cosine.'], MMR, semantic=True),
    entry('hybrid_content_mmr', 'TF-IDF + Embeddings + MMR', HybridContentMMR(),
          'Fuses lexical TF-IDF and semantic embedding similarities before MMR diversification.',
          ['Compute lexical and semantic scores in [0, 1].', 'Blend relevance and item-item similarity with weight α.', 'Re-rank top candidates with MMR.'],
          'relevance = α × TF-IDF + (1 − α) × embeddings ; then MMR',
          ['Content-only fusion; does not use collaborative ratings.', 'Requires prepared semantic model.'],
          {**MMR, 'alpha': {'default': .5, 'min': 0, 'max': 1, 'label': 'α lexical', 'help': '1 = lexical only; 0 = semantic only.'}}, semantic=True),
    entry('genre_filter', 'Genre Filter + Top Rated', GenreFilter(),
          'Hard filter: keeps titles sharing enough genres with your profile and a minimum rating, best matches first.',
          ['Take your preferred genres (and the genres of titles you liked) as the profile.', 'Keep only titles with at least `min_matches` of those genres and a rating ≥ `min_rating`.',
           'Sort by number of matching genres, then by rating, then by popularity.'],
          'keep(i) = |genres(i) ∩ profile| ≥ min_matches ∧ rating(i) ≥ min_rating ; sort by (matches, rating)',
          ['Strict: a too demanding filter returns few or no titles.', 'Ignores tags, synopsis and other users.', 'Without any genre in the profile it falls back to popularity.'],
          {'min_matches': {'default': 1, 'min': 1, 'max': 5, 'label': 'Min matching genres', 'help': 'A title must share at least this many genres with your profile.'},
           'min_rating': {'default': 0, 'min': 0, 'max': 10, 'label': 'Min rating', 'help': 'Titles below this community rating are filtered out.'}},
          family='filtering'),
    entry('rule_scoring', 'Weighted Rules (points)', RuleScoring(),
          'Transparent point system: each rule gives weighted points and the total ranks the titles.',
          ['Build the profile (genres and tags) from your preferences and liked titles.', 'Keep titles matching at least one profile genre or tag.',
           'Award points: matching genres, matching tags, rating, recency (all weights adjustable).', 'Rank by total points; the card shows each rule’s contribution.'],
          'points(i) = w_g·#genres + w_t·#tags + w_r·rating/10 + w_y·recency',
          ['Weights are chosen by hand, not learned.', 'Recency is relative to the catalogue year range.', 'Without genres or tags in the profile it falls back to popularity.'],
          {'genre_weight': {'default': 3, 'min': 0, 'max': 10, 'label': 'Genre weight', 'help': 'Points per matching genre.'},
           'tag_weight': {'default': 1, 'min': 0, 'max': 10, 'label': 'Tag weight', 'help': 'Points per matching tag.'},
           'rating_weight': {'default': 2, 'min': 0, 'max': 10, 'label': 'Rating weight', 'help': 'Points for a perfect 10/10 rating (scaled).'},
           'recency_weight': {'default': 0.5, 'min': 0, 'max': 10, 'label': 'Recency weight', 'help': 'Points for the newest titles (scaled by release year).'}},
          family='filtering'),
    entry('hidden_gems', 'Hidden Gems (rating vs popularity)', HiddenGems(),
          'Non-personalized rule: excellent ratings but little-known titles.',
          ['Compute the popularity cut-off at the chosen percentile of the catalogue.', 'Keep titles with rating ≥ `min_rating` and popularity ≤ cut-off.', 'Sort by rating, least popular first on ties.'],
          'keep(i) = rating(i) ≥ min_rating ∧ popularity(i) ≤ percentile_p(popularity)',
          ['Same list for everyone.', 'Popularity mixes member counts and interactions, so it shifts as users interact.'],
          {'min_rating': {'default': 8.5, 'min': 0, 'max': 10, 'label': 'Min rating', 'help': 'Minimum community rating.'},
           'popularity_percentile': {'default': 50, 'min': 1, 'max': 100, 'label': 'Popularity percentile', 'help': 'Only titles at or below this popularity percentile are kept.'}},
          family='filtering'),
    entry('popular', 'Popularity Baseline', Popular(),
          'Non-personalized baseline ranking titles by community interaction and member counts.',
          ['Sort active titles by distinct interaction/member popularity, then ID.'], 'score(i) = interaction_popularity(i)',
          ['Non-personalized; favors widely known titles over niche matches.'], family='baselines'),
    entry('content', 'Jaccard Keyword Overlap', LegacyContent(),
          'Legacy set-overlap baseline preserved from early versions for benchmarking.',
          ['Tokenize profile and resource metadata into word sets and compute the Jaccard index.'],
          'Jaccard(A, B) = |A ∩ B| / |A ∪ B|', ['No term weighting (IDF) or semantic matching.'], family='baselines'),
]
REGISTRY = {row['id']: row for row in ENTRIES}


def describe(row, include_source=False):
    result = {k: v for k, v in row.items() if k != 'algorithm'}
    state = encoder.status()
    result['available'] = not row['semantic'] or state['state'] == 'ready'
    result['model_status'] = state if row['semantic'] else None
    if include_source:
        own_file = row['algorithm'].__class__.__module__.rsplit('.', 1)[-1] + '.py'
        companions = ['base.py']
        if row['id'] in ('tfidf', 'tfidf_mmr', 'hybrid_content_mmr', 'hybrid_collab_content'):
            companions.append('text_features.py')
        if 'candidate_pool' in row['parameters']:
            companions.append('mmr.py')
        if row['semantic']:
            companions.append('semantic.py')
        if row['id'] == 'hybrid_collab_content':
            companions.extend(['tfidf.py', 'collaboratifs.py'])
        if row['id'] == 'matrix_factorization':
            companions.append('collaboratifs.py')
        companions.append('popular.py')
        root = Path(__file__).resolve().parent
        result['sources'] = [{'path': 'app/recommenders/' + f, 'content': (root / f).read_text()}
                             for f in dict.fromkeys([own_file, *companions]) if (root / f).exists()]
    return result
