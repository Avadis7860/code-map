import { reticulate } from '@/lib' // ré-export nommé du barrel → suivi vers src/lib/util.ts
import { warp } from '@/lib' // via `export *` du barrel → suivi vers src/lib/util.ts
import { Engine } from '@/svc'

const HANDLERS: Record<string, () => void> = {}

export const Home = () => {
  const local = () => reticulate(1) // closure locale
  local() // -> local
  reticulate(2) // -> import (barrel nommé suivi)
  warp() // -> import (barrel étoilé suivi)
  helper() // -> direct (même fichier)
  const e = new Engine()
  e.start() // -> heuristic (méthode `start` à propriétaire unique : Engine)
  HANDLERS['x']() // -> indirect (dispatch dynamique)
  return null
}

function helper(): void {
  // module-scope du même fichier → cible `direct`
}
