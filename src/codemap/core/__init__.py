"""core — socle stdlib partagé (roots, hashing, jsonl, walk).

Source UNIQUE de ce qui, dans le vault, avait divergé en copies. Zéro dépendance, importé par toutes
les couches. Contrairement au vault, on utilise des imports de package normaux (`from codemap.core
import hashing`) : plus de `sys.path.insert` ni de faux orphelins.
"""
