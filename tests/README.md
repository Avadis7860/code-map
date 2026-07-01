# tests/ — stratégie

Suite `pytest` (correctif #13 : les tests d'origine étaient dispersés dans le vault). Objectifs :

1. **Correction par langage** : chaque extracteur produit le schéma `Symbol` attendu sur une fixture
   minimale (`fixtures/py_sample`, `fixtures/ts_sample`).
2. **Neutralité de la requête** : `where`/`list` fonctionnent identiquement quel que soit le moteur qui
   a produit `symbols.jsonl`.
3. **Graphe & rollup** : `imports`/`callers`/`subsystems` corrects sur les fixtures.
4. **Déterminisme** : deux builds successifs → `symbols.jsonl` byte-identique (skip incrémental).

## Conventions

- **Jamais de vrai basename du projet dans une fixture de test** : des noms fictifs uniquement — un vrai
  nom polluerait un graphe de scripts s'il était scanné (leçon vault `test_literals_pollute_script_graph`).
- Fixtures **minuscules** (2-3 fichiers) : on teste la mécanique, pas un vrai repo.
- Pas de dépendance réseau ; l'extra `[ts]` requis pour les tests TS (skip propre si absent via
  `pytest.importorskip`).

## Cross-OS

Un test de déterminisme compare le hash du manifest entre deux builds ; à étendre en CI matrice
(WSL/Debian/macOS) le jour où on met en place l'intégration continue.
