"""hashing — hash de fraîcheur partagé (socle stdlib-pur).

SOURCE UNIQUE du sha256-de-texte qui alimente les manifests de fraîcheur des index dérivés
(`symbols.manifest.json`, `scripts.manifest.json`, `code-map.manifest.json`) et leur relecture. UN seul
hash juge tous les dérivés → pas de copies divergentes entre écriture et relecture.

Port : vault `lib/core/hashing.py` (inchangé). Correctif multi-OS (#11) : le texte hashé est lu en
newline-universel par les appelants (`Path.read_text()` traduit CRLF→LF), donc le même fichier produit
le même hash sur WSL / Debian / macOS quel que soit `git core.autocrlf`. Voir `docs/multi-os.md`.
"""
from __future__ import annotations

import hashlib


def sha_text(text: str) -> str:
    """sha256 hexdigest du texte encodé UTF-8 (errors=replace → total sur tout contenu)."""
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()
