// Fixture des enrichisseurs de symboles TS (#P7) — noms fictifs.

export const settings = { retries: 3 } // const objet non-UPPER
export const order = [1, 2, 3] // const tableau non-UPPER

export enum Phase {
  Idle,
  Running = 2,
  Done,
}

export namespace Geo {
  export function project(): number {
    return 1
  }
}

// barrel : ré-exports (nommé + aliasé)
export { reticulate } from './util'
export { warp as blink } from './util'

export default function () {
  return 42
}
