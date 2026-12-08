import type { AlgorithmInfo, CatalogItem, CatalogResponse, MoodInfo, RecommendationResponse, UserProfile, WatchlistStatus } from './types'

const TOKEN_KEY = 'animatch_auth_token'
let token = typeof window !== 'undefined' ? window.localStorage.getItem(TOKEN_KEY) || '' : ''

export function setToken(value: string) {
  token = value
  if (typeof window !== 'undefined') {
    if (value) window.localStorage.setItem(TOKEN_KEY, value)
    else window.localStorage.removeItem(TOKEN_KEY)
  }
}

export function getToken() {
  return token
}

export async function api<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch('/api' + path, {
    ...options,
    headers: {
      ...(options.body instanceof Blob ? {} : { 'Content-Type': 'application/json' }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  })
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(typeof data.detail === 'string' ? data.detail : `Error ${response.status}`)
  }
  return response.status === 204 ? (undefined as T) : response.json()
}

type Params = Record<string, string | number | undefined>

function query(params: Params) {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== '' && v !== 0) qs.set(k, String(v))
  }
  return qs.toString()
}

export const fetchCatalog = (params: Params) => api<CatalogResponse>(`/catalog?${query(params)}`)
export const fetchTitle = (idOrSlug: string) => api<CatalogItem>(`/catalog/${encodeURIComponent(idOrSlug)}`)
export const fetchAlgorithms = () =>
  api<{ families: { id: string; name: string; description: string }[]; algorithms: AlgorithmInfo[] }>('/algorithms')
export const fetchMoods = () => api<{ moods: MoodInfo[] }>('/moods')
export const fetchSimilar = (idOrSlug: string, params: Params = {}) =>
  api<RecommendationResponse>(`/similar/${encodeURIComponent(idOrSlug)}?${query(params)}`)
export const fetchMoodRecommendations = (moodId: string, algorithm = 'tfidf', mediaType = '', limit = 12) =>
  api<RecommendationResponse & { mood: MoodInfo }>(`/moods/${encodeURIComponent(moodId)}?${query({ algorithm, media_type: mediaType, limit })}`)
export const fetchRankings = (category: string, mediaType = '', genre = '', limit = 30) =>
  api<{ category: string; items: CatalogItem[] }>(`/rankings?${query({ category, media_type: mediaType, genre, limit })}`)
export const fetchPersonalized = (body: {
  algorithm: string
  limit?: number
  interests: string[]
  favorites: string[]
  ratings: Record<string, number>
  media_type?: string
}) => api<RecommendationResponse>('/recommendations', { method: 'POST', body: JSON.stringify(body) })
export const enrichPosters = () => api<{ checked: number; updated: number }>('/catalog/enrich-posters?limit=30', { method: 'POST' })
export const login = (email: string, password: string) =>
  api<{ access_token: string }>('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) })
export const fetchMe = () => api<UserProfile>('/me')

export function syncFeedbackToServer(
  id: string,
  payload: { favorite: boolean; rating: number | null; watchlist_status: WatchlistStatus | null; progress: number },
) {
  if (!token) return Promise.resolve()
  return api(`/resources/${encodeURIComponent(id)}/feedback`, {
    method: 'PUT',
    body: JSON.stringify({ useful: payload.rating !== null ? payload.rating >= 7 : null, ...payload }),
  }).catch(() => undefined)
}

export type TitleInput = {
  title: string; english_title: string; japanese_title: string; media_type: string; format: string
  genres: string[]; tags: string[]; description: string; score: number; release_year: number | null
  status: string; episodes: number | null; chapters: number | null; studio: string; poster_url: string
  members_count?: number; archived?: boolean
}
export const createTitle = (data: TitleInput) => api<CatalogItem>('/admin/titles', { method: 'POST', body: JSON.stringify(data) })
export const fetchAdminTitles = () => api<CatalogItem[]>('/admin/titles')
export const updateTitle = (id: string, data: TitleInput) =>
  api<CatalogItem>(`/admin/titles/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify(data) })
export const uploadPoster = (id: string, file: File) =>
  api<CatalogItem>(`/admin/titles/${encodeURIComponent(id)}/poster`, { method: 'PUT', body: file, headers: { 'Content-Type': file.type || 'application/octet-stream' } })
