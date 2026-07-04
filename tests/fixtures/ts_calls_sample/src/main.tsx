import { createRoot } from 'react-dom/client'
import { App } from './App'

// bootstrap d'app : createRoot(...).render(<App/>) → entry point `app:App` (analogue __main__)
createRoot(document.getElementById('root')!).render(<App />)
