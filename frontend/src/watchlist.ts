import { useEffect, useState } from 'react'
import { syncFeedbackToServer } from './api'
import type { WatchlistEntry, WatchlistStatus } from './types'

const STORAGE_KEY = 'animatch_watchlist_v1'
const GENRES_KEY = 'animatch_preferred_genres_v1'

type StoreState = { entries: Record<string, WatchlistEntry>; genres: string[] }

function loadState(): StoreState {
  try {
    const rawEntries = window.localStorage.getItem(STORAGE_KEY)
    const rawGenres = window.localStorage.getItem(GENRES_KEY)
    return { entries: rawEntries ? JSON.parse(rawEntries) : {}, genres: rawGenres ? JSON.parse(rawGenres) : [] }
  } catch {
    return { entries: {}, genres: [] }
  }
}

const listeners = new Set<() => void>()
let memoryState: StoreState = typeof window !== 'undefined' ? loadState() : { entries: {}, genres: [] }

function commit(next: StoreState) {
  memoryState = next
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next.entries))
    window.localStorage.setItem(GENRES_KEY, JSON.stringify(next.genres))
  } catch {
    // storage quota / private mode: keep in-memory state only
  }
  listeners.forEach(fn => fn())
}

export function upsertWatchlist(id: string, patch: Partial<Omit<WatchlistEntry, 'id' | 'updatedAt'>>) {
  const prev: WatchlistEntry = memoryState.entries[id] || { id, status: 'plan_to_watch', rating: null, favorite: false, progress: 0, updatedAt: '' }
  const updated: WatchlistEntry = { ...prev, ...patch, id, updatedAt: new Date().toISOString() }
  commit({ ...memoryState, entries: { ...memoryState.entries, [id]: updated } })
  void syncFeedbackToServer(id, { favorite: updated.favorite, rating: updated.rating, watchlist_status: updated.status, progress: updated.progress })
}

export function removeFromWatchlist(id: string) {
  const next = { ...memoryState.entries }
  delete next[id]
  commit({ ...memoryState, entries: next })
}

export function setPreferredGenres(genres: string[]) {
  commit({ ...memoryState, genres: Array.from(new Set(genres)) })
}

export function togglePreferredGenre(genre: string) {
  setPreferredGenres(memoryState.genres.includes(genre) ? memoryState.genres.filter(g => g !== genre) : [...memoryState.genres, genre])
}

export function useWatchlist() {
  const [state, setState] = useState<StoreState>(memoryState)
  useEffect(() => {
    const sync = () => setState(memoryState)
    listeners.add(sync)
    return () => {
      listeners.delete(sync)
    }
  }, [])
  const entriesList = Object.values(state.entries)
  return {
    entries: state.entries,
    entriesList,
    genres: state.genres,
    favorites: entriesList.filter(e => e.favorite).map(e => e.id),
    ratings: Object.fromEntries(entriesList.filter(e => e.rating !== null).map(e => [e.id, e.rating as number])) as Record<string, number>,
    upsert: upsertWatchlist,
    remove: removeFromWatchlist,
    toggleGenre: togglePreferredGenre,
  }
}

export const STATUS_LABELS: Record<WatchlistStatus, { anime: string; manga: string }> = {
  watching: { anime: 'Watching', manga: 'Reading' },
  plan_to_watch: { anime: 'Plan to Watch', manga: 'Plan to Read' },
  completed: { anime: 'Completed', manga: 'Completed' },
  on_hold: { anime: 'On Hold', manga: 'On Hold' },
  dropped: { anime: 'Dropped', manga: 'Dropped' },
}
export const STATUS_ORDER: WatchlistStatus[] = ['watching', 'plan_to_watch', 'completed', 'on_hold', 'dropped']
