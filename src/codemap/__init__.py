"""codemap — carte de code déterministe et multi-langage (Python + TypeScript).

Package autonome distillé de l'outillage `code-map` du vault, rendu générique (aucun chemin en dur) et
empaqueté. Voir `docs/architecture.md` pour les couches et `docs/schema-contract.md` pour les schémas.

API publique stable (re-exports) : à compléter au fil de l'extraction, outil par outil.
"""
from __future__ import annotations

__version__ = "0.1.0"

# Version du CONTRAT de schéma (jsonl + manifests), distincte de la version du package. Évolution
# **additive** : bump mineur quand on AJOUTE un `kind`/champ (jamais de retrait/renommage d'un champ figé).
# Exposée dans chaque manifest (`schema_version`) pour qu'un consommateur négocie (cf. docs/schema-contract).
# 1.1.0 : ajout des symboles imbriqués (closures/classes), champs de classe (`kind:"field"`), décorateurs,
# type aliases Python (`kind:"type"`), marqueur async — tous additifs.
# 1.2.0 : ajout de la valeur `resolution:"local"` dans `calls.jsonl` (P3 — fonction locale/closure, alias
# de fonction suivi, méthode via type local inféré) ; un consommateur 1.1 la traite comme une arête résolue.
# 1.3.0 : P6 — surface de contrat AJOUTÉE (additive) : enveloppe de sortie uniforme (`ok`+`schema_version`
# sur tout verbe), flag `--schema-version` (négociation), verbes de graphe d'appels `paths`/`callers
# --transitive`, pagination `where` (`total`+`offset`). Aucun champ de record jsonl retiré/renommé ; un
# consommateur 1.2 ignore les nouveautés. Le bump rend `--schema-version` signifiant pour la négociation et
# invalide proprement le cache d'index côté consommateur (clé += schema_version).
# 1.4.0 : P7 — parité TypeScript (additive). Nouveau moteur `calls-ts-v1` (graphe d'appels TS fusionné dans
# `calls.jsonl`) + entry points TS (routes tanstack/react-router, bootstrap `createRoot().render`) → `flow`
# marche sur le TS ; nouveaux `kind` de symboles TS (`reexport` de barrel, `field` d'enum) ; l'engine
# du manifest peut lister deux moteurs (`calls-py-v1+calls-ts-v1`). Aucun champ retiré. Le bump est VOULU : il
# invalide le cache cockpit (clé (sha, schema)) → les projets TS déjà indexés se reconstruisent AVEC leurs
# flots TS (dogfood exact du mécanisme du trou porté #1, P6).
# 1.5.0 : découverte d'entry points SCOPÉE au produit — le tooling (dot-dossiers : `.claude`, `.github`…) et
# le scope de test (`tests/`, `fixtures/`, `test_*.py`, `*_test.py`, `conftest.py`) ne remontent plus comme
# opérations (ils polluaient le sélecteur Flow de chaque projet et créaient de fausses collisions `cli:main`).
# N'affecte QUE `find_entrypoints`/le manifest d'entrypoints — `symbols.jsonl`/`calls.jsonl` restent
# INCHANGÉS (la carte reste complète). Aucun champ retiré. Le bump est VOULU : il invalide le cache cockpit
# (clé (sha, schema)) → les opérations déjà indexées se reconstruisent, nettoyées.
# 1.6.0 : dé-bruitage des appels `indirect` — un appel de méthode au nom BUILTIN (`get`/`resolve`/`keys`/…,
# cf. `_BUILTIN_METHODS`) sur un receveur au type inconnu est désormais traité comme EXTERNE → omis (comme
# `.read_text` déjà), au lieu d'être une fausse arête `indirect` juste parce que le nom collisionne avec une
# méthode projet. `indirect_ratio` ne compte plus que le vrai dispatch dynamique (dispatch-table, getattr).
# Le receveur TYPÉ reste résolu (inférence de type, avant l'heuristique). Aucun champ/kind retiré ; changement
# de comportement (moins d'arêtes). Bump VOULU : invalide le cache cockpit → les flots se reconstruisent nets.
SCHEMA_VERSION = "1.6.0"
