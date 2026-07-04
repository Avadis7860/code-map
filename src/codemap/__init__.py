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
SCHEMA_VERSION = "1.3.0"
