export type MediaType = 'anime' | 'manga'

export interface CatalogItem {
  id: string
  slug: string
  title: string
  english_title: string
  japanese_title: string
  description: string
  topic: string
  level: string
  kind: 'video' | 'file'
  media_type: MediaType
  format: string
  duration: number
  url: string
  tags: string[]
  genres: string[]
  score: number
  members_count: number
  release_year: number | null
  status: string
  episodes: number | null
  chapters: number | null
  studio: string
  poster_url: string
  archived?: boolean
  reason?: string
  explanation?: string
  rank?: number
  match_score?: number
}

export interface CatalogResponse {
  items: CatalogItem[]
  total: number
  offset: number
  limit: number
  facets: { genres: string[]; years: number[]; formats: string[]; statuses: string[] }
}

export interface AlgorithmInfo {
  id: string
  name: string
  family: string
  version: string
  summary: string
  steps: string[]
  formula: string
  limitations: string[]
  semantic: boolean
  available: boolean
}

export interface RecommendationResponse {
  algorithm: string
  effective_algorithm: string
  fallback: boolean
  version: string
  elapsed_ms: number
  reason: string
  metadata: Record<string, unknown>
  items: CatalogItem[]
  target?: CatalogItem
}

export interface MoodInfo {
  id: string
  name: string
  tagline: string
  genres: string[]
  tags: string[]
  year_max: number | null
}

export type WatchlistStatus = 'plan_to_watch' | 'watching' | 'completed' | 'on_hold' | 'dropped'

export interface WatchlistEntry {
  id: string
  status: WatchlistStatus
  rating: number | null
  favorite: boolean
  progress: number
  updatedAt: string
}

export interface UserProfile {
  id?: string
  email: string
  interests: string[]
  role: string
}
