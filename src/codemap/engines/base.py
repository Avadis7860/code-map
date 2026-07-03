"""base — contrat d'extraction par langage (schéma figé, moteur pluggable).

Le `Symbol` (schéma `symbols.jsonl`) et le protocole `Extractor` sont le point de couplage FIGÉ entre
les langages et les couches du dessus. Ajouter un langage = fournir un `Extractor` qui émet des `Symbol`
au même schéma ; rien d'autre ne change. Voir `docs/schema-contract.md`.
"""
from __future__ import annotations

from typing import NotRequired, Protocol, TypedDict


class Symbol(TypedDict):
    """Un symbole exporté par un extracteur (schéma figé — cf. docs/schema-contract.md).

    Évolution **additive** (schema 1.1) : `kind` accepte désormais `field` (attribut/champ de classe) ;
    `scope` peut être un **qualname pointé** pour un symbole imbriqué (`Outer.Inner`, `factory`) ;
    `decorators` (optionnel, présent si non vide) porte les décorateurs unparse'd. Aucun champ retiré.
    """

    name: str
    kind: str          # function | method | class | type | const | field | module
    signature: str
    file: str          # chemin POSIX relatif à la racine indexée
    line: int
    scope: str         # "module", nom de classe, ou qualname pointé de la portée englobante
    lang: str          # python | typescript
    lead: str          # 1re ligne de docstring/JSDoc, ≤80c
    hash: str          # sha256 du segment source du symbole
    decorators: NotRequired[list[str]]  # décorateurs unparse'd (absent si aucun) — additif 1.1


class Extractor(Protocol):
    """Un moteur d'extraction pour un langage.

    `engine` : identifiant versionné du moteur (ex. `ast-py-v1`). `suffixes` : extensions gérées.
    `skip_suffixes` : extensions à ignorer même si couvertes (ex. `.d.ts` = déclarations pures).
    `extract_file` : symboles d'un fichier ; **best-effort** — renvoie `[]` si le parse échoue ou si
    une dépendance optionnelle manque, JAMAIS une exception (la carte ne doit pas casser un dispatch).
    """

    engine: str
    suffixes: tuple[str, ...]
    skip_suffixes: tuple[str, ...]

    def available(self) -> bool:
        """True si l'extracteur peut produire des symboles (dépendances présentes)."""
        ...

    def extract_file(self, src: str, rel: str) -> list[Symbol]:
        """Symboles d'un fichier source (`rel` = chemin POSIX relatif). `[]` si indisponible/parse KO."""
        ...
