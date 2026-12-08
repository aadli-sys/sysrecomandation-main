import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { api, createTitle, fetchAdminTitles, updateTitle, uploadPoster, type TitleInput } from './api'
import type { CatalogItem } from './types'
import './admin.css'
import { Analytics } from './Analytics'
import { Algorithms } from './Algorithms'

type Participant = { id: string; email: string; participant: string; bootstrap: boolean }

const blank = {
  id: '', media_type: 'anime', title: '', english_title: '', japanese_title: '', format: 'TV', studio: '', genres: '', tags: '',
  release_year: '', count: '', score: '', status: 'Finished', description: '', poster_url: '', members_count: 0, archived: false,
}
type Form = typeof blank

const list = (text: string) => text.split(',').map(t => t.trim()).filter(Boolean)

function toForm(t: CatalogItem): Form {
  const count = t.media_type === 'anime' ? t.episodes : t.chapters
  return {
    id: t.id, media_type: t.media_type, title: t.title, english_title: t.english_title, japanese_title: t.japanese_title,
    format: t.format, studio: t.studio, genres: t.genres.join(', '), tags: t.tags.join(', '),
    release_year: t.release_year === null ? '' : String(t.release_year), count: count === null ? '' : String(count),
    score: t.score ? String(t.score) : '', status: t.status, description: t.description, poster_url: t.poster_url,
    members_count: t.members_count, archived: !!t.archived,
  }
}

export function Admin({ onChange }: { onChange: () => void }) {
  const [view, setView] = useState('content')
  const [titles, setTitles] = useState<CatalogItem[]>([])
  const [participants, setParticipants] = useState<Participant[]>([])
  const [form, setForm] = useState<Form>(blank)
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState('')
  const [filter, setFilter] = useState({ q: '', type: '' })
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  async function reload() {
    const [t, p] = await Promise.all([fetchAdminTitles(), api<Participant[]>('/admin/participants')])
    setTitles(t)
    setParticipants(p)
    onChange()
  }
  useEffect(() => { void reload().catch(e => setError((e as Error).message)) }, [])
  useEffect(() => {
    if (!file) { setPreview(''); return }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  async function run(action: () => Promise<void>) {
    setBusy(true); setError(''); setMessage('')
    try { await action(); await reload() } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  const set = (key: keyof Form, value: string | boolean | number) => setForm(f => ({ ...f, [key]: value }))
  const isAnime = form.media_type === 'anime'
  const shown = useMemo(() => titles.filter(t =>
    (!filter.q || `${t.title} ${t.english_title} ${t.studio}`.toLowerCase().includes(filter.q.toLowerCase())) &&
    (filter.type === '' || (filter.type === 'archived' ? t.archived : t.media_type === filter.type))), [titles, filter])

  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    void run(async () => {
      const count = form.count ? Number(form.count) : null
      const payload: TitleInput = {
        title: form.title, english_title: form.english_title, japanese_title: form.japanese_title, media_type: form.media_type,
        format: form.format || (isAnime ? 'TV' : 'Manga'), genres: list(form.genres), tags: list(form.tags), description: form.description,
        score: form.score ? Number(form.score) : 0, release_year: form.release_year ? Number(form.release_year) : null,
        status: form.status, episodes: isAnime ? count : null, chapters: isAnime ? null : count, studio: form.studio,
        poster_url: file ? '' : form.poster_url, members_count: form.members_count, archived: form.archived,
      }
      const editing = !!form.id
      let saved = editing ? await updateTitle(form.id, payload) : await createTitle(payload)
      if (file) saved = await uploadPoster(saved.id, file)
      setForm(editing ? toForm(saved) : blank)
      setFile(null)
      setMessage(editing ? 'Titre modifié.' : `« ${saved.english_title || saved.title} » ajouté au catalogue.`)
    })
  }

  const menu = <nav className="admin-tabs" aria-label="Administration">{[['content', 'Catalogue'], ['accounts', 'Comptes'], ['analytics', 'Activité'], ['algorithms', 'Algorithmes']].map(([id, label]) => <button key={id} aria-pressed={view === id} onClick={() => setView(id)}>{label}</button>)}</nav>
  if (view === 'analytics') return <>{menu}<Analytics /></>
  if (view === 'algorithms') return <>{menu}<Algorithms /></>

  if (view === 'accounts') return (
    <section className="admin">{menu}<span className="eyebrow">GESTION DES COMPTES</span><h1>Comptes utilisateurs</h1>
      {error && <p role="alert" className="alert">{error}</p>}{message && <p role="status">{message}</p>}
      <div className="admin-grid">
        <section className="detail"><h2>Créer un compte utilisateur</h2>
          <form onSubmit={e => { e.preventDefault(); const f = e.currentTarget, data = new FormData(f); void run(async () => { await api('/admin/learners', { method: 'POST', body: JSON.stringify(Object.fromEntries(data)) }); f.reset(); setMessage('Compte créé. Transmettez les identifiants à l’utilisateur.') }) }}>
            <label>E-mail<input name="email" type="email" required autoComplete="off" /></label>
            <label>Mot de passe initial (12 caractères minimum)<input name="password" type="password" required minLength={12} autoComplete="new-password" /></label>
            <button className="primary" disabled={busy}>Créer le compte</button>
          </form>
          <p className="muted small">Un compte permet de synchroniser notes et favoris sur le serveur. La suppression d’un compte et de ses données se fait dans l’onglet « Activité ».</p>
        </section>
        <section className="detail"><h2>Comptes existants ({participants.length})</h2>
          {participants.length === 0 && <p className="muted">Aucun compte utilisateur.</p>}
          {participants.map(p => <div className="admin-row" key={p.id}><span className="row-main"><strong>{p.email}</strong><small>{p.email.endsWith('@animatch.local') ? 'Profil d’exemple (filtrage collaboratif)' : p.bootstrap ? 'Compte de démonstration' : 'Utilisateur'}</small></span></div>)}
        </section>
      </div>
    </section>
  )

  return (
    <section className="admin">{menu}<span className="eyebrow">GESTION DU CATALOGUE</span><h1>Administration AniMatch</h1>
      {error && <p role="alert" className="alert">{error}</p>}{message && <p role="status">{message}</p>}
      <div className="admin-grid">
        <section className="detail"><h2>{form.id ? 'Modifier le titre' : 'Ajouter un anime ou un manga'}</h2>
          <form onSubmit={save}>
            <label>Type<select value={form.media_type} disabled={!!form.id} onChange={e => { set('media_type', e.target.value); set('format', e.target.value === 'anime' ? 'TV' : 'Manga') }}><option value="anime">Anime</option><option value="manga">Manga / Manhwa</option></select></label>
            <label>Titre *<input required maxLength={200} value={form.title} onChange={e => set('title', e.target.value)} /></label>
            <label>Titre anglais<input maxLength={200} value={form.english_title} onChange={e => set('english_title', e.target.value)} /></label>
            <label>Titre japonais<input maxLength={200} value={form.japanese_title} onChange={e => set('japanese_title', e.target.value)} /></label>
            <label>Format<input value={form.format} onChange={e => set('format', e.target.value)} placeholder={isAnime ? 'TV, Movie, OVA, ONA…' : 'Manga, Manhwa…'} /></label>
            <label>{isAnime ? 'Studio' : 'Auteur'}<input value={form.studio} onChange={e => set('studio', e.target.value)} /></label>
            <label>Genres (séparés par des virgules)<input value={form.genres} onChange={e => set('genres', e.target.value)} placeholder="Action, Drama" /></label>
            <label>Tags (séparés par des virgules)<input value={form.tags} onChange={e => set('tags', e.target.value)} placeholder="dark, seinen" /></label>
            <label>Année de sortie<input type="number" min="1900" max="2100" value={form.release_year} onChange={e => set('release_year', e.target.value)} /></label>
            <label>{isAnime ? 'Nombre d’épisodes' : 'Nombre de chapitres'}<input type="number" min="0" value={form.count} onChange={e => set('count', e.target.value)} /></label>
            <label>Note (0 à 10)<input type="number" min="0" max="10" step="0.01" value={form.score} onChange={e => set('score', e.target.value)} /></label>
            <label>Statut<select value={form.status} onChange={e => set('status', e.target.value)}>{['Finished', 'Airing', 'Publishing', 'On Hiatus', 'Upcoming'].map(s => <option key={s}>{s}</option>)}</select></label>
            <label>Synopsis<textarea maxLength={5000} value={form.description} onChange={e => set('description', e.target.value)} /></label>
            <div className="admin-image">
              <div className="admin-preview">{preview || form.poster_url ? <img src={preview || form.poster_url} alt="Aperçu de l’image" referrerPolicy="no-referrer" /> : <small>Pas d’image</small>}</div>
              <div className="admin-image-fields">
                <label>Image de présentation (PNG, JPEG ou WebP, 5 Mo maximum)<input type="file" accept="image/png,image/jpeg,image/webp" onChange={e => setFile(e.target.files?.[0] ?? null)} /></label>
                <label>…ou adresse de l’image<input type="url" placeholder="https://…" disabled={!!file} value={form.poster_url} onChange={e => set('poster_url', e.target.value)} /></label>
              </div>
            </div>
            <label><input type="checkbox" checked={form.archived} onChange={e => set('archived', e.target.checked)} /> Archiver ce titre (masqué du catalogue public)</label>
            <button className="primary" disabled={busy || !form.title.trim()}>{busy ? 'Enregistrement…' : form.id ? 'Enregistrer les modifications' : 'Ajouter au catalogue'}</button>
            <button type="button" className="text-button" onClick={() => { setForm(blank); setFile(null); setMessage(''); setError('') }}>Nouveau titre</button>
          </form>
        </section>
        <section className="detail"><h2>Catalogue ({shown.length}/{titles.length})</h2>
          <div className="admin-filters">
            <input placeholder="Rechercher un titre…" value={filter.q} onChange={e => setFilter({ ...filter, q: e.target.value })} />
            <select value={filter.type} onChange={e => setFilter({ ...filter, type: e.target.value })}><option value="">Tous</option><option value="anime">Anime</option><option value="manga">Manga</option><option value="archived">Archivés</option></select>
          </div>
          <div className="admin-list">
            {shown.map(t => (
              <button key={t.id} className="admin-row" onClick={() => { setForm(toForm(t)); setFile(null); setMessage(''); window.scrollTo({ top: 0, behavior: 'smooth' }) }}>
                {t.poster_url ? <img className="admin-thumb" src={t.poster_url} alt="" loading="lazy" referrerPolicy="no-referrer" /> : <span className="admin-thumb" />}
                <span className="row-main"><strong>{t.english_title || t.title}</strong><small>{t.media_type === 'anime' ? 'Anime' : 'Manga'} · {t.format} · ★ {t.score.toFixed(2)}{t.archived ? ' · Archivé' : ''}</small></span>
                <span>Modifier →</span>
              </button>
            ))}
            {shown.length === 0 && <p className="muted">Aucun titre.</p>}
          </div>
        </section>
      </div>
    </section>
  )
}
