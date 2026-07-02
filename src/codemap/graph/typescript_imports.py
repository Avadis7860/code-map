"""typescript_imports — graphe d'imports TypeScript (résolution des imports relatifs). DIFFÉRÉ (#9).

Nouveau module : le vault n'avait AUCUN graphe d'imports TS (`imports`/`callers` ne marchaient que pour
Python). Objectif : via tree-sitter, extraire les `import … from './x'` / `require('./x')`, résoudre les
spécifieurs relatifs en chemins du périmètre (extensions `.ts/.tsx/index.ts`, alias `tsconfig` paths en
option), et émettre les mêmes arêtes `imports`/`imported_by` que le graphe Python → `scripts.jsonl`
devient multi-langage bout-en-bout.

**Statut : scaffoldé, non implémenté.** À concevoir + implémenter + VALIDER sur un repo TS cobaye
(critère : `callers`/`imports` corrects sur un petit projet React). Tracé comme feature dédiée — ne pas
bloquer le reste de l'extraction dessus.

Points de conception ouverts (à trancher lors de l'implémentation) :
  - résolution des barrels (`index.ts` ré-exportant) et des alias `tsconfig.json#compilerOptions.paths` ;
  - imports de type only (`import type`) : arête ou non ?
  - imports de packages node (non relatifs) : ignorés (hors périmètre), comme les imports stdlib Python.
"""
from __future__ import annotations

from pathlib import Path

from codemap.config import Config


def build(root: Path, config: Config) -> list[dict]:
    """Arêtes d'imports TS pour le périmètre. DIFFÉRÉ."""
    raise NotImplementedError("différé (#9) : graphe d'imports TS — valider sur repo cobaye avant d'activer")
