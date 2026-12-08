import { createRoot } from 'react-dom/client'
import { AdminPage, AboutPage, CatalogPage, DetailPage, HomePage, MoodPage, RankingsPage, SimilarPage, WatchlistPage } from './pages'
import { Footer, EmptyState, Link, Navbar } from './components'
import { useRoute } from './router'
import './style.css'

function Routes() {
  const { pathname, search } = useRoute()
  const parts = pathname.split('/').filter(Boolean)
  const [root, arg] = [parts[0] ?? '', parts[1] ? decodeURIComponent(parts[1]) : '']
  switch (root) {
    case '': return <HomePage />
    case 'anime': return arg ? <DetailPage idOrSlug={arg} /> : <CatalogPage mediaType="anime" search={search} />
    case 'manga': return arg ? <DetailPage idOrSlug={arg} /> : <CatalogPage mediaType="manga" search={search} />
    case 'similar': return <SimilarPage slug={arg} />
    case 'mood': return <MoodPage />
    case 'top-anime': case 'top-manga': case 'rankings': return <RankingsPage />
    case 'watchlist': return <WatchlistPage />
    case 'about': return <AboutPage />
    case 'admin': return <AdminPage />
    default: return <div className="container"><EmptyState title="Page not found"><Link to="/" className="btn btn-primary">Back home</Link></EmptyState></div>
  }
}

function App() {
  return <><Navbar /><main><Routes /></main><Footer /></>
}

createRoot(document.getElementById('root')!).render(<App />)
