import { useEffect, useState, type ReactNode } from 'react'
import { fetchAlgorithms } from './api'
import { navigate, useRoute } from './router'
import type { AlgorithmInfo, CatalogItem, RecommendationResponse } from './types'
import { STATUS_LABELS, STATUS_ORDER, useWatchlist } from './watchlist'
import type { WatchlistStatus } from './types'

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [state, setState] = useState<{ data: T | null; loading: boolean; error: string }>({ data: null, loading: true, error: '' })
  useEffect(() => {
    let active = true
    setState(s => ({ ...s, loading: true, error: '' }))
    fn()
      .then(data => { if (active) setState({ data, loading: false, error: '' }) })
      .catch((e: Error) => { if (active) setState({ data: null, loading: false, error: e.message }) })
    return () => { active = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  return state
}

export function Link({ to, className, children }: { to: string; className?: string; children: ReactNode }) {
  return (
    <a href={to} className={className} onClick={e => {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
      e.preventDefault()
      navigate(to)
    }}>{children}</a>
  )
}

export const detailPath = (item: CatalogItem) => `/${item.media_type}/${item.slug || item.id}`
export const displayTitle = (item: CatalogItem) => item.english_title || item.title

export function Poster({ item }: { item: CatalogItem }) {
  const [broken, setBroken] = useState(false)
  if (item.poster_url && !broken) {
    return <img className="poster-img" src={item.poster_url} alt={displayTitle(item)} loading="lazy" referrerPolicy="no-referrer" onError={() => setBroken(true)} />
  }
  return (
    <div className="poster-fallback" role="img" aria-label={displayTitle(item)}>
      <span className="chip chip-purple">{item.genres[0] || item.media_type}</span>
      <span className="poster-fallback-title">{displayTitle(item)}</span>
      <small className="muted">{item.japanese_title}</small>
    </div>
  )
}

export function lengthLabel(item: CatalogItem) {
  if (item.media_type === 'anime') return item.episodes ? `${item.episodes} ep` : '—'
  return item.chapters ? `${item.chapters} ch` : '—'
}

export function MediaCard({ item }: { item: CatalogItem }) {
  const { entries, upsert } = useWatchlist()
  const saved = entries[item.id]
  return (
    <article className="media-card">
      <Link to={detailPath(item)} className="poster-wrap">
        <Poster item={item} />
        {item.score > 0 && <span className="poster-score-pill">★ {item.score.toFixed(2)}</span>}
        <span className="poster-type-pill">{item.format}</span>
        {item.rank !== undefined && <span className="rank-pill">#{item.rank}</span>}
      </Link>
      <div className="card-body">
        <Link to={detailPath(item)} className="card-title">{displayTitle(item)}</Link>
        <div className="card-meta">
          <span>{item.release_year ?? '—'} · {lengthLabel(item)}</span>
          <button className={'btn btn-sm ' + (saved ? 'btn-secondary' : 'btn-primary')} onClick={() => saved ? upsert(item.id, { favorite: !saved.favorite }) : upsert(item.id, { status: 'plan_to_watch' })}>
            {saved ? (saved.favorite ? '♥' : '♡') : '+ List'}
          </button>
        </div>
        <div className="tag-row">{item.genres.slice(0, 3).map(g => <span key={g} className="chip">{g}</span>)}</div>
        {item.explanation && <p className="card-explanation">{item.explanation}</p>}
      </div>
    </article>
  )
}

export function MediaGrid({ items }: { items: CatalogItem[] }) {
  return <div className="media-grid">{items.map(i => <MediaCard key={i.id} item={i} />)}</div>
}

export function SkeletonGrid({ count = 8 }: { count?: number }) {
  return (
    <div className="media-grid" aria-busy="true" aria-label="Loading">
      {Array.from({ length: count }, (_, i) => <div key={i} className="skeleton-card"><div className="skeleton skeleton-poster" /><div className="skeleton skeleton-line" /><div className="skeleton skeleton-line short" /></div>)}
    </div>
  )
}

export function EmptyState({ title, text, children }: { title: string; text?: string; children?: ReactNode }) {
  return <div className="state-box"><h3>{title}</h3>{text && <p className="muted">{text}</p>}{children}</div>
}

export function ErrorState({ message }: { message: string }) {
  return <div className="state-box error" role="alert"><h3>Something went wrong</h3><p className="muted">{message}</p></div>
}

export function Async<T>({ state, skeleton = 8, children, emptyIf }: {
  state: { data: T | null; loading: boolean; error: string }
  skeleton?: number
  children: (data: T) => ReactNode
  emptyIf?: (data: T) => boolean
}) {
  if (state.loading && !state.data) return <SkeletonGrid count={skeleton} />
  if (state.error) return <ErrorState message={state.error} />
  if (!state.data) return null
  if (emptyIf && emptyIf(state.data)) return <EmptyState title="Nothing found" text="Try different filters or add some ratings to your list." />
  return <>{children(state.data)}</>
}

export function useAlgorithms() {
  const state = useAsync(fetchAlgorithms, [])
  return state.data?.algorithms ?? ([] as AlgorithmInfo[])
}

export function AlgorithmSelect({ value, onChange, only }: { value: string; onChange: (v: string) => void; only?: string[] }) {
  const algorithms = useAlgorithms().filter(a => !only || only.includes(a.id))
  return (
    <label className="field">
      <span>Algorithm</span>
      <select className="select" value={value} onChange={e => onChange(e.target.value)}>
        {algorithms.length === 0 && <option value={value}>{value}</option>}
        {algorithms.map(a => <option key={a.id} value={a.id} disabled={!a.available}>{a.name}{a.available ? '' : ' (model not prepared)'}</option>)}
      </select>
    </label>
  )
}

export function AlgorithmNotice({ result }: { result: RecommendationResponse | null }) {
  if (!result) return null
  return (
    <p className={'notice' + (result.fallback ? ' warn' : '')}>
      {result.fallback ? `Not enough signal for “${result.algorithm}” — used “${result.effective_algorithm}” instead. ` : ''}
      {result.reason} <span className="muted">· {result.elapsed_ms} ms</span>
    </p>
  )
}

export function ListControls({ item }: { item: CatalogItem }) {
  const { entries, upsert, remove } = useWatchlist()
  const entry = entries[item.id]
  const kind = item.media_type
  return (
    <div className="panel list-controls">
      <h3>{kind === 'anime' ? 'Watchlist' : 'Reading list'}</h3>
      <div className="controls-row">
        <label className="field"><span>Status</span>
          <select className="select" value={entry?.status ?? ''} onChange={e => e.target.value ? upsert(item.id, { status: e.target.value as WatchlistStatus }) : remove(item.id)}>
            <option value="">Not in list</option>
            {STATUS_ORDER.map(s => <option key={s} value={s}>{STATUS_LABELS[s][kind]}</option>)}
          </select>
        </label>
        <label className="field"><span>Your rating</span>
          <select className="select" value={entry?.rating ?? ''} onChange={e => upsert(item.id, { rating: e.target.value ? Number(e.target.value) : null })}>
            <option value="">Not rated</option>
            {[10, 9, 8, 7, 6, 5, 4, 3, 2, 1].map(n => <option key={n} value={n}>{n} / 10</option>)}
          </select>
        </label>
        <button className={'btn ' + (entry?.favorite ? 'btn-primary' : 'btn-secondary')} onClick={() => upsert(item.id, { favorite: !entry?.favorite })}>
          {entry?.favorite ? '♥ Favorite' : '♡ Add to favorites'}
        </button>
      </div>
      <p className="muted small">Saved in your browser. Ratings feed the collaborative algorithms.</p>
    </div>
  )
}

const NAV: [string, string][] = [['/', 'Home'], ['/anime', 'Anime'], ['/manga', 'Manga'], ['/similar', 'Similar'], ['/mood', 'Mood'], ['/top-anime', 'Rankings'], ['/watchlist', 'My List'], ['/about', 'About']]

export function Navbar() {
  const { pathname } = useRoute()
  const { entriesList } = useWatchlist()
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  useEffect(() => setOpen(false), [pathname])
  const active = (to: string) => (to === '/' ? pathname === '/' : pathname === to || pathname.startsWith(to + '/') || (to === '/top-anime' && pathname.startsWith('/top')))
  return (
    <header className="navbar">
      <div className="navbar-inner">
        <Link to="/" className="brand"><span className="brand-mark">A</span>AniMatch</Link>
        <button className="mobile-toggle" onClick={() => setOpen(!open)} aria-label="Menu">☰</button>
        <nav className={'nav-links' + (open ? ' open' : '')}>
          {NAV.map(([to, label]) => (
            <Link key={to} to={to} className={'nav-link' + (active(to) ? ' active' : '')}>
              {label}{to === '/watchlist' && entriesList.length > 0 && <span className="nav-badge">{entriesList.length}</span>}
            </Link>
          ))}
        </nav>
        <form className="nav-search" onSubmit={e => { e.preventDefault(); navigate('/anime?q=' + encodeURIComponent(q.trim())) }}>
          <input aria-label="Search" placeholder="Search anime…" value={q} onChange={e => setQ(e.target.value)} />
        </form>
      </div>
    </header>
  )
}

export function Footer() {
  return (
    <footer className="footer">
      <div className="container footer-inner">
        <span>AniMatch — find your next obsession.</span>
        <span className="muted">Transparent recommendations · <Link to="/about">How it works</Link> · <Link to="/admin">Admin</Link></span>
      </div>
    </footer>
  )
}
