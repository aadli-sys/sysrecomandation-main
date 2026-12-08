import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react'
import { enrichPosters, fetchCatalog, fetchMe, fetchMoodRecommendations, fetchMoods, fetchPersonalized, fetchRankings, fetchSimilar, fetchTitle, login, setToken, getToken } from './api'
import { Admin } from './Admin'
import { Async, AlgorithmNotice, AlgorithmSelect, EmptyState, Link, ListControls, MediaGrid, Poster, SkeletonGrid, displayTitle, lengthLabel, useAlgorithms, useAsync, detailPath } from './components'
import { navigate } from './router'
import type { CatalogItem, CatalogResponse, MediaType, RecommendationResponse, UserProfile, WatchlistStatus } from './types'
import { STATUS_LABELS, STATUS_ORDER, useWatchlist } from './watchlist'

function SectionHeader({ title, sub, action }: { title: string; sub?: string; action?: ReactNode }) {
  return <div className="section-header"><div><h2>{title}</h2>{sub && <p className="section-sub">{sub}</p>}</div>{action}</div>
}

/* ---------------- Home ---------------- */
export function HomePage() {
  const { favorites, ratings, genres, toggleGenre } = useWatchlist()
  const [algorithm, setAlgorithm] = useState('hybrid_collab_content')
  const [q, setQ] = useState('')
  const facets = useAsync(() => fetchCatalog({ limit: 1 }), [])
  const personalized = genres.length > 0 || favorites.length > 0 || Object.keys(ratings).length > 0
  const key = JSON.stringify({ favorites, ratings, genres, algorithm, personalized })
  const recs = useAsync<RecommendationResponse>(() => fetchPersonalized({ algorithm: personalized ? algorithm : 'popular', limit: 12, interests: genres, favorites, ratings }), [key])
  const trending = useAsync(() => fetchRankings('trending', '', '', 6), [])
  const top = useAsync(() => fetchRankings('top_rated', 'anime', '', 6), [])

  return (
    <div className="container">
      <section className="hero">
        <span className="eyebrow">Anime & Manga discovery</span>
        <h1>Find your next <span>obsession.</span></h1>
        <p>Tell us what you love. AniMatch compares genres, ratings and what similar fans enjoy — and shows you exactly why each title is recommended.</p>
        <form className="hero-search" onSubmit={e => { e.preventDefault(); navigate('/anime?q=' + encodeURIComponent(q.trim())) }}>
          <input className="input" placeholder="Search a title, studio, genre…" value={q} onChange={e => setQ(e.target.value)} />
          <button className="btn btn-primary">Search</button>
        </form>
        <div className="hero-ctas">
          <Link to="/similar" className="btn btn-secondary">Anime like…</Link>
          <Link to="/mood" className="btn btn-secondary">Pick a mood</Link>
          <Link to="/top-anime" className="btn btn-secondary">Top rankings</Link>
        </div>
      </section>

      <section className="section">
        <SectionHeader title={personalized ? 'Recommended for you' : 'Popular right now'} sub={personalized ? 'Based on your genres, ratings and favorites.' : 'Pick favorite genres or rate a few titles to personalize this list.'}
          action={<AlgorithmSelect value={algorithm} onChange={setAlgorithm} />} />
        <div className="tag-row genre-picker">
          {(facets.data?.facets.genres ?? []).map(g => <button key={g} className={'chip-btn' + (genres.includes(g) ? ' active' : '')} onClick={() => toggleGenre(g)}>{g}</button>)}
        </div>
        {personalized && <AlgorithmNotice result={recs.data} />}
        <Async state={recs} skeleton={6} emptyIf={d => d.items.length === 0}>{d => <MediaGrid items={d.items} />}</Async>
      </section>

      <section className="section">
        <SectionHeader title="Trending" sub="Airing and publishing now, plus recent hits." action={<Link to="/top-anime" className="btn btn-ghost">See rankings →</Link>} />
        <Async state={trending} skeleton={6}>{d => <MediaGrid items={d.items} />}</Async>
      </section>

      <section className="section">
        <SectionHeader title="Top rated anime" />
        <Async state={top} skeleton={6}>{d => <MediaGrid items={d.items} />}</Async>
      </section>
    </div>
  )
}

/* ---------------- Catalog (anime / manga) ---------------- */
export function CatalogPage({ mediaType, search }: { mediaType: MediaType; search: string }) {
  const params = new URLSearchParams(search)
  const [filters, setFilters] = useState({ q: params.get('q') || '', genre: '', min_rating: '', year: '', status: '', format: '', length: '', sort: 'popular' })
  const [debounced, setDebounced] = useState(filters)
  const [limit, setLimit] = useState(24)
  useEffect(() => { const t = setTimeout(() => setDebounced(filters), 250); return () => clearTimeout(t) }, [filters])
  useEffect(() => setFilters(f => ({ ...f, q: new URLSearchParams(search).get('q') || '' })), [search, mediaType])
  const set = (k: string, v: string) => { setLimit(24); setFilters(f => ({ ...f, [k]: v })) }
  const state = useAsync(() => fetchCatalog({ ...debounced, min_rating: Number(debounced.min_rating) || 0, year: Number(debounced.year) || 0, media_type: mediaType, limit }), [debounced, mediaType, limit])
  const facets = state.data?.facets
  const lengthLabels = mediaType === 'anime' ? ['Short (≤12 ep)', 'Medium (13–26)', 'Long (27+)'] : ['Short (≤12 ch)', 'Medium (13–26)', 'Long (27+)']
  return (
    <div className="container">
      <SectionHeader title={mediaType === 'anime' ? 'Anime' : 'Manga'} sub={state.data ? `${state.data.total} titles` : 'Loading…'} />
      <div className="filters-bar">
        <input className="input" placeholder="Search…" value={filters.q} onChange={e => set('q', e.target.value)} />
        <select className="select" value={filters.genre} onChange={e => set('genre', e.target.value)}><option value="">All genres</option>{facets?.genres.map(g => <option key={g}>{g}</option>)}</select>
        <select className="select" value={filters.min_rating} onChange={e => set('min_rating', e.target.value)}><option value="">Any rating</option>{[9, 8.5, 8, 7].map(r => <option key={r} value={r}>★ {r}+</option>)}</select>
        <select className="select" value={filters.year} onChange={e => set('year', e.target.value)}><option value="">Any year</option>{facets?.years.map(y => <option key={y}>{y}</option>)}</select>
        <select className="select" value={filters.status} onChange={e => set('status', e.target.value)}><option value="">Any status</option>{facets?.statuses.map(s => <option key={s}>{s}</option>)}</select>
        <select className="select" value={filters.format} onChange={e => set('format', e.target.value)}><option value="">Any format</option>{facets?.formats.map(f => <option key={f}>{f}</option>)}</select>
        <select className="select" value={filters.length} onChange={e => set('length', e.target.value)}><option value="">Any length</option>{['short', 'medium', 'long'].map((l, i) => <option key={l} value={l}>{lengthLabels[i]}</option>)}</select>
        <select className="select" value={filters.sort} onChange={e => set('sort', e.target.value)}>
          <option value="popular">Most popular</option><option value="rating">Top rated</option><option value="recent">Newest</option><option value="episodes">Longest</option><option value="alpha">A–Z</option>
        </select>
      </div>
      <Async state={state} emptyIf={d => d.items.length === 0}>
        {d => (<>
          <MediaGrid items={d.items} />
          {d.items.length < d.total && <div className="center"><button className="btn btn-secondary" onClick={() => setLimit(l => l + 24)}>Load more</button></div>}
        </>)}
      </Async>
    </div>
  )
}

/* ---------------- Detail ---------------- */
export function DetailPage({ idOrSlug }: { idOrSlug: string }) {
  const item = useAsync(() => fetchTitle(idOrSlug), [idOrSlug])
  const [algorithm, setAlgorithm] = useState('tfidf')
  const similar = useAsync(() => fetchSimilar(idOrSlug, { algorithm, limit: 6 }), [idOrSlug, algorithm])
  if (item.loading && !item.data) return <div className="container"><SkeletonGrid count={2} /></div>
  if (item.error || !item.data) return <div className="container"><EmptyState title="Title not found" text={item.error}><Link to="/" className="btn btn-primary">Back home</Link></EmptyState></div>
  const t = item.data
  const count = t.media_type === 'anime' ? `${t.episodes ?? '—'} episodes` : `${t.chapters ?? '—'} chapters`
  return (
    <div className="container">
      <div className="detail-hero">
        <div className="detail-poster"><Poster item={t} /></div>
        <div>
          <span className="eyebrow">{t.media_type} · {t.format}</span>
          <h1 className="detail-title">{displayTitle(t)}</h1>
          <p className="muted">{[t.title !== displayTitle(t) ? t.title : '', t.japanese_title].filter(Boolean).join(' · ')}</p>
          <div className="stats-row">
            <div className="stat-box"><small>Score</small><strong>★ {t.score.toFixed(2)}</strong></div>
            <div className="stat-box"><small>Members</small><strong>{t.members_count.toLocaleString()}</strong></div>
            <div className="stat-box"><small>Year</small><strong>{t.release_year ?? '—'}</strong></div>
            <div className="stat-box"><small>Status</small><strong>{t.status}</strong></div>
            <div className="stat-box"><small>Length</small><strong>{count}</strong></div>
            <div className="stat-box"><small>{t.media_type === 'anime' ? 'Studio' : 'Author'}</small><strong>{t.studio || '—'}</strong></div>
          </div>
          <p className="synopsis">{t.description}</p>
          <div className="tag-row">{t.genres.map(g => <Link key={g} to={`/${t.media_type}?q=${encodeURIComponent(g)}`} className="chip chip-purple">{g}</Link>)}{t.tags.map(g => <span key={g} className="chip">#{g}</span>)}</div>
          <ListControls item={t} />
          <div className="hero-ctas"><Link to={`/similar/${t.slug || t.id}`} className="btn btn-primary">Find similar titles →</Link></div>
        </div>
      </div>
      <section className="section">
        <SectionHeader title={`${t.media_type === 'anime' ? 'Anime' : 'Titles'} like ${displayTitle(t)}`} action={<AlgorithmSelect value={algorithm} onChange={setAlgorithm} />} />
        <AlgorithmNotice result={similar.data} />
        <Async state={similar} skeleton={6} emptyIf={d => d.items.length === 0}>{d => <MediaGrid items={d.items} />}</Async>
      </section>
    </div>
  )
}

/* ---------------- Similar ---------------- */
export function SimilarPage({ slug }: { slug: string }) {
  const [algorithm, setAlgorithm] = useState('tfidf')
  const [mediaType, setMediaType] = useState('')
  const [genre, setGenre] = useState('')
  const [minRating, setMinRating] = useState('')
  const [q, setQ] = useState('')
  const [dq, setDq] = useState('')
  useEffect(() => { const t = setTimeout(() => setDq(q), 250); return () => clearTimeout(t) }, [q])
  const genres = useAsync(() => fetchCatalog({ limit: 1 }), [])
  const suggestions = useAsync<CatalogResponse | null>(() => (dq.trim() ? fetchCatalog({ q: dq, limit: 8 }) : Promise.resolve(null)), [dq])
  const result = useAsync<RecommendationResponse | null>(() => (slug ? fetchSimilar(slug, { algorithm, media_type: mediaType, genre, min_rating: Number(minRating) || 0, limit: 18 }) : Promise.resolve(null)), [slug, algorithm, mediaType, genre, minRating])
  return (
    <div className="container">
      <SectionHeader title="Find similar titles" sub="Pick a title you loved and see what shares its DNA." />
      <div className="panel search-panel">
        <input className="input" placeholder="Search a title you liked…" value={q} onChange={e => setQ(e.target.value)} />
        {suggestions.data && suggestions.data.items.length > 0 && (
          <ul className="suggestions">{suggestions.data.items.map(i => <li key={i.id}><button onClick={() => { setQ(''); navigate('/similar/' + (i.slug || i.id)) }}>{displayTitle(i)} <span className="muted">· {i.media_type} · {i.release_year}</span></button></li>)}</ul>
        )}
      </div>
      {!slug && <EmptyState title="Choose a title" text="Search above, or start from a popular pick."><div className="tag-row">{['cowboy-bebop', 'attack-on-titan', 'frieren-beyond-journeys-end', 'haikyuu', 'berserk-manga'].map(s => <Link key={s} to={'/similar/' + s} className="chip-btn">{s.replace(/-/g, ' ')}</Link>)}</div></EmptyState>}
      {slug && (<>
        <div className="filters-bar">
          <AlgorithmSelect value={algorithm} onChange={setAlgorithm} />
          <label className="field"><span>Type</span><select className="select" value={mediaType} onChange={e => setMediaType(e.target.value)}><option value="">Anime & Manga</option><option value="anime">Anime</option><option value="manga">Manga</option></select></label>
          <label className="field"><span>Genre</span><select className="select" value={genre} onChange={e => setGenre(e.target.value)}><option value="">Any</option>{genres.data?.facets.genres.map(g => <option key={g}>{g}</option>)}</select></label>
          <label className="field"><span>Min rating</span><select className="select" value={minRating} onChange={e => setMinRating(e.target.value)}><option value="">Any</option>{[9, 8.5, 8, 7].map(r => <option key={r} value={r}>★ {r}+</option>)}</select></label>
        </div>
        {result.data?.target && <p className="notice">Because you liked <Link to={detailPath(result.data.target)}><strong>{displayTitle(result.data.target)}</strong></Link></p>}
        <AlgorithmNotice result={result.data} />
        <Async state={result} emptyIf={d => !d || d.items.length === 0}>{d => (d ? <MediaGrid items={d.items} /> : null)}</Async>
      </>)}
    </div>
  )
}

/* ---------------- Mood ---------------- */
export function MoodPage() {
  const moods = useAsync(fetchMoods, [])
  const [mood, setMood] = useState('')
  const [algorithm, setAlgorithm] = useState('tfidf')
  const [mediaType, setMediaType] = useState('')
  const result = useAsync<RecommendationResponse | null>(() => (mood ? fetchMoodRecommendations(mood, algorithm, mediaType, 18) : Promise.resolve(null)), [mood, algorithm, mediaType])
  return (
    <div className="container">
      <SectionHeader title="What are you in the mood for?" sub="Each mood maps transparently to genres and tags — no hidden magic." />
      <Async state={moods} skeleton={4}>{d => (
        <div className="mood-grid">{d.moods.map(m => (
          <button key={m.id} className={'mood-card' + (mood === m.id ? ' active' : '')} onClick={() => setMood(m.id)}>
            <strong>{m.name}</strong><p className="muted small">{m.tagline}</p>
            <div className="tag-row">{m.genres.map(g => <span key={g} className="chip">{g}</span>)}</div>
          </button>))}</div>
      )}</Async>
      {mood && (<>
        <div className="filters-bar">
          <AlgorithmSelect value={algorithm} onChange={setAlgorithm} only={['tfidf', 'tfidf_mmr', 'genre_filter', 'rule_scoring', 'hidden_gems', 'popular', 'content']} />
          <label className="field"><span>Type</span><select className="select" value={mediaType} onChange={e => setMediaType(e.target.value)}><option value="">Anime & Manga</option><option value="anime">Anime</option><option value="manga">Manga</option></select></label>
        </div>
        <AlgorithmNotice result={result.data} />
        <Async state={result} emptyIf={d => !d || d.items.length === 0}>{d => (d ? <MediaGrid items={d.items} /> : null)}</Async>
      </>)}
    </div>
  )
}

/* ---------------- Rankings ---------------- */
const CATEGORIES: [string, string][] = [['top_rated', 'Top rated'], ['most_popular', 'Most popular'], ['trending', 'Trending'], ['short_anime', 'Short anime'], ['movies', 'Movies'], ['by_genre', 'By genre']]
export function RankingsPage() {
  const [category, setCategory] = useState('top_rated')
  const [mediaType, setMediaType] = useState('anime')
  const [genre, setGenre] = useState('')
  const genres = useAsync(() => fetchCatalog({ limit: 1 }), [])
  const state = useAsync(() => fetchRankings(category, mediaType, category === 'by_genre' ? genre : '', 30), [category, mediaType, genre])
  return (
    <div className="container">
      <SectionHeader title="Rankings" action={<div className="tabs">{['anime', 'manga', ''].map(m => <button key={m} className={'tab' + (mediaType === m ? ' active' : '')} onClick={() => setMediaType(m)}>{m === 'anime' ? 'Anime' : m === 'manga' ? 'Manga' : 'Both'}</button>)}</div>} />
      <div className="tabs">{CATEGORIES.map(([id, label]) => <button key={id} className={'tab' + (category === id ? ' active' : '')} onClick={() => setCategory(id)}>{label}</button>)}</div>
      {category === 'by_genre' && <div className="tag-row genre-picker">{genres.data?.facets.genres.map(g => <button key={g} className={'chip-btn' + (genre === g ? ' active' : '')} onClick={() => setGenre(g)}>{g}</button>)}</div>}
      <Async state={state} emptyIf={d => d.items.length === 0}>{d => <MediaGrid items={d.items} />}</Async>
    </div>
  )
}

/* ---------------- Watchlist ---------------- */
export function WatchlistPage() {
  const { entriesList, upsert, remove } = useWatchlist()
  const [tab, setTab] = useState<WatchlistStatus | 'favorites'>('watching')
  const catalog = useAsync(() => fetchCatalog({ limit: 100 }), [])
  const byId = useMemo(() => new Map<string, CatalogItem>((catalog.data?.items ?? []).map(i => [i.id, i] as [string, CatalogItem])), [catalog.data])
  const rows = entriesList.filter(e => (tab === 'favorites' ? e.favorite : e.status === tab)).sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
  return (
    <div className="container">
      <SectionHeader title="My list" sub="Watchlist and reading list — stored locally in your browser." />
      <div className="tabs">
        {STATUS_ORDER.map(s => <button key={s} className={'tab' + (tab === s ? ' active' : '')} onClick={() => setTab(s)}>{STATUS_LABELS[s].anime} / {STATUS_LABELS[s].manga} <span className="nav-badge">{entriesList.filter(e => e.status === s).length}</span></button>)}
        <button className={'tab' + (tab === 'favorites' ? ' active' : '')} onClick={() => setTab('favorites')}>♥ Favorites</button>
      </div>
      {catalog.loading && !catalog.data ? <SkeletonGrid count={4} /> : rows.length === 0 ? (
        <EmptyState title="Nothing here yet" text="Add titles from any card with “+ List”."><Link to="/anime" className="btn btn-primary">Browse anime</Link></EmptyState>
      ) : (
        <div className="list-rows">{rows.map(e => {
          const item = byId.get(e.id) as CatalogItem | undefined
          if (!item) return null
          return (
            <div key={e.id} className="panel list-row">
              <Link to={detailPath(item)} className="list-thumb"><Poster item={item} /></Link>
              <div className="list-info">
                <Link to={detailPath(item)}><strong>{displayTitle(item)}</strong></Link>
                <span className="muted small">{item.media_type} · {item.format} · {lengthLabel(item)} · ★ {item.score.toFixed(2)}</span>
              </div>
              <select className="select" value={e.status} onChange={ev => upsert(e.id, { status: ev.target.value as WatchlistStatus })}>{STATUS_ORDER.map(s => <option key={s} value={s}>{STATUS_LABELS[s][item.media_type]}</option>)}</select>
              <select className="select" value={e.rating ?? ''} onChange={ev => upsert(e.id, { rating: ev.target.value ? Number(ev.target.value) : null })}><option value="">Rate</option>{[10, 9, 8, 7, 6, 5, 4, 3, 2, 1].map(n => <option key={n} value={n}>{n}</option>)}</select>
              <button className="btn btn-sm btn-secondary" onClick={() => upsert(e.id, { favorite: !e.favorite })}>{e.favorite ? '♥' : '♡'}</button>
              <button className="btn btn-sm btn-ghost" onClick={() => remove(e.id)}>Remove</button>
            </div>
          )
        })}</div>
      )}
    </div>
  )
}

/* ---------------- About ---------------- */
export function AboutPage() {
  const algorithms = useAlgorithms()
  const [msg, setMsg] = useState('')
  return (
    <div className="container narrow">
      <SectionHeader title="How AniMatch works" sub="Every recommendation comes with a reason, and every algorithm is documented." />
      <div className="panel"><p>AniMatch is a recommendation lab for anime and manga. Pick genres, rate titles or start from one you love; the engine ranks the catalogue with the algorithm you choose and explains the result. When an algorithm has no usable signal, it says so and falls back to popularity — never silently.</p>
        <p className="muted">Cover art is optional: it comes from the free AniList / Jikan APIs and is cached. Without internet access, generated placeholders are shown.</p>
        <button className="btn btn-secondary" onClick={() => { setMsg('Fetching…'); enrichPosters().then(r => setMsg(`Checked ${r.checked}, updated ${r.updated} covers. Reload the page.`)).catch(e => setMsg(e.message)) }}>Load cover art</button> <span className="muted small">{msg}</span></div>
      <h2 className="mt">Algorithms</h2>
      {algorithms.map(a => (
        <details key={a.id} className="panel algo">
          <summary><strong>{a.name}</strong> <span className="chip">{a.family}</span></summary>
          <p>{a.summary}</p>
          <code className="formula">{a.formula}</code>
          <ol>{a.steps.map(s => <li key={s}>{s}</li>)}</ol>
          <p className="muted small"><strong>Limitations:</strong> {a.limitations.join(' ')}</p>
        </details>
      ))}
    </div>
  )
}

/* ---------------- Admin ---------------- */
export function AdminPage() {
  const [user, setUser] = useState<UserProfile | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { if (getToken()) fetchMe().then(setUser).catch(() => setToken('')) }, [])
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    try {
      setError('')
      const auth = await login(String(form.get('email')), String(form.get('password')))
      setToken(auth.access_token)
      setUser(await fetchMe())
    } catch (err) { setToken(''); setError((err as Error).message) }
  }
  if (!user) return (
    <div className="container narrow"><SectionHeader title="Admin sign-in" sub="Catalogue management, analytics and the Algorithm Lab." />
      <form className="panel login-form" onSubmit={submit}>
        <label className="field"><span>Email</span><input className="input" name="email" type="email" required autoComplete="username" /></label>
        <label className="field"><span>Password</span><input className="input" name="password" type="password" required autoComplete="current-password" /></label>
        {error && <p className="notice warn" role="alert">{error}</p>}
        <button className="btn btn-primary">Sign in</button>
      </form></div>
  )
  if (user.role !== 'admin') return <div className="container"><EmptyState title="Administrator access required" text={`Signed in as ${user.email}.`}><button className="btn btn-secondary" onClick={() => { setToken(''); setUser(null) }}>Sign out</button></EmptyState></div>
  return (
    <div className="container">
      <SectionHeader title="Administration AniMatch" sub={user.email} action={<button className="btn btn-secondary" onClick={() => { setToken(''); setUser(null) }}>Sign out</button>} />
      <div className="admin-shell"><Admin onChange={() => undefined} /></div>
    </div>
  )
}
