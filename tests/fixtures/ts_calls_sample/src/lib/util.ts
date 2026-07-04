export function reticulate(n: number): number {
  return n * 2
}

export function warp(): void {
  // no-op — cible d'un `export *` (suivi de barrel étoilé)
}
