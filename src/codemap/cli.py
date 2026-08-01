"""cli — porte d'entrée unifiée `codemap` (remplace le trio repomap/gen_*/code_map du vault).

Une commande, des sous-commandes, un `--root`, un `.codemap.toml`. Le câblage argparse est complet ici
(la STRUCTURE de la CLI est figée) ; chaque handler délègue à sa couche. Les couches non encore portées
lèvent `NotImplementedError` avec un pointeur de port — le squelette s'exécute et `--help` fonctionne.

Sous-commandes :
  build                    (re)construit tous les index (symboles + graphe + rollup), incrémental
  map                      rend la carte markdown portable (stdout)
  where <intention>        localise un symbole par intention
  callers <cible>          qui appelle / importe une cible
  imports <cible>          ce qu'une cible importe
  subsystems               vue d'altitude des sous-systèmes
  subsystem <nom>          détail d'un sous-système
  check                    cohérence + fraîcheur de l'index local (sources, contrat, rollup)

Les verbes de LECTURE annoncent d'eux-mêmes un index périmé, sur **stderr** (cf. `_warn_stale`) : le JSON
de stdout reste le contrat, la fraîcheur est une information d'ergonomie qui n'y entre pas.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from codemap import SCHEMA_VERSION, __version__
from codemap.config import Config
from codemap.core import roots

INDEX_DIRNAME = ".codemap"  # emplacement des index sous la racine du repo (correctif #7)
INDEX_SENTINEL = "symbols.jsonl"  # marqueur « un build a réellement tourné » (tout `build` l'écrit)

_borrow_warned = False


def _warn_borrow(main_root: Path) -> None:
    """Annonce l'emprunt d'index sur **stderr** — le JSON de stdout reste intact (l'enveloppe est un contrat
    figé : y ajouter un champ imposerait un bump, donc un rebuild d'index chez tous les consommateurs, pour
    une information d'ergonomie CLI). Invariant maison respecté : jamais de cap silencieux.

    Émis **une seule fois par invocation** de `main()` (qui remet le drapeau à zéro) : `main()` re-résout
    pour sa garde `needs_index`, le message sortirait sinon en double."""
    global _borrow_warned
    if _borrow_warned:
        return
    _borrow_warned = True
    print(f"⚠ index emprunté au répertoire principal ({main_root})", file=sys.stderr)
    print("  → ne voit pas le code de cette worktree ; `codemap build` pour l'à-jour", file=sys.stderr)


_STALE_CAP = 5      # fichiers nommés par catégorie ; le reste est COMPTÉ, jamais tu (invariant maison)


def _fmt_files(paths: list[str]) -> str:
    """Liste bornée : au plus `_STALE_CAP` chemins, puis le compte du reste. « Jamais de cap silencieux »
    est un invariant du repo — un cap qui ne s'annonce pas est un mensonge par omission."""
    rest = len(paths) - _STALE_CAP
    head = ", ".join(paths[:_STALE_CAP])
    return f"{head} … +{rest} autre(s)" if rest > 0 else head


def _warn_stale(res: dict) -> None:
    """Annonce la péremption de l'index sur **stderr** — même contrat que `_warn_borrow` : le JSON de stdout
    n'est pas touché (l'enveloppe est un contrat inter-consommateurs, un champ de plus = un bump = un
    rebuild d'index partout).

    POURQUOI AUX VERBES DE LECTURE et pas seulement dans `check` (défaut mesuré le 2026-08-01) : `check`
    savait déjà tout, mais personne ne le tape avant une question. Les agents lisent par `where`/`subsystem`/
    `callers`, qui servaient leurs adresses avec l'autorité d'un index et **0 octet sur stderr**. Spécimen :
    dans `task-map`, `codemap where` rendait 3 lignes fausses sur 16 pour `src/taskmap/graph.py` (+9 chacune)
    en répondant `"ok": true`. Un faux-positif coûte plus cher qu'une absence : il supprime le doute.

    Porte sur l'**état de l'index**, pas sur la réponse rendue : un fichier jamais indexé n'apparaît dans
    aucun hit — restreindre l'avertissement aux fichiers cités serait muet là où le silence est le plus
    dangereux (le vide confiant).

    Réutilise `query.check` tel quel : c'est déjà l'auto-diagnostic de l'index local, il distingue déjà les
    trois causes qui n'ont pas le même remède. Un second calculateur de fraîcheur dériverait du premier.

    COÛT, MESURÉ ET ASSUMÉ (2026-08-01, 5 tirs par branche sur le plus gros repo de la famille — cockpit,
    339 fichiers) : `codemap where` passe de **0,17 s** à **0,22 s** (pire cas 0,25 s), soit **+50 ms** —
    le re-hachage des sources, qui EST le travail. Le prix est proportionnel à la taille du repo (docs-map
    paie ~1 ms pour 47 fichiers) et ne se réduit pas sans mentir : un index « un peu » périmé reste périmé,
    échantillonner ferait un faux vert. Le critère que je m'étais donné en concevant était ≤ 200 ms ; il est
    **manqué de 10 %**, et c'est écrit ici plutôt que corrigé après coup — un seuil qu'on déplace au moment
    de le franchir ne mesure plus rien.
    """
    if "files" not in res or res.get("ok"):        # index absent (déjà dit ailleurs) ou frais → silence
        return
    cats = (("∅", "jamais indexé(s)", res.get("added", [])),
            ("≠", "modifié(s) depuis le build", res.get("stale", [])),
            ("–", "disparu(s) du disque", res.get("removed", [])))
    resume = [f"{len(v)} {label}" for _, label, v in cats if v]
    if reason := res.get("reason"):                # contrat de schéma / moteurs, ou rollup en retard
        resume.append(reason.split(" — ")[0])
    print(f"⚠ index périmé — {', '.join(resume) or 'cause non détaillée'}", file=sys.stderr)
    for sigil, _, v in cats:
        if v:
            print(f"  {sigil} {_fmt_files(v)}", file=sys.stderr)
    print("  → `codemap build` pour l'à-jour", file=sys.stderr)


class _SchemaVersionAction(argparse.Action):
    """`--schema-version` : imprime la version du CONTRAT (jsonl+manifests) et sort — comme `--version`
    mais pour la négociation inter-repos (P6). Un consommateur (cockpit) l'interroge SANS index bâti pour
    câbler sa clé de cache / vérifier la compat, avant tout `build`."""

    def __init__(self, option_strings, dest, **kw):  # noqa: ANN001
        super().__init__(option_strings, dest, nargs=0, **kw)

    def __call__(self, parser, namespace, values, option_string=None):  # noqa: ANN001
        print(SCHEMA_VERSION)
        parser.exit()


def _resolve(root_opt: str | None, out_opt: str | None = None, *,
             borrow: bool = False) -> tuple[Path, Path, Config]:
    """Résout (racine, dossier d'index, config) pour toute sous-commande.

    `out_opt` (`--out`, P5) surcharge l'emplacement de l'index (défaut `<root>/.codemap`) — pour bâtir OU
    lire un index hors du repo (source read-only, cache dédié). Partagé par TOUTES les sous-commandes :
    `build --out X` écrit dans X, et `where/flow/... --out X` y lisent (sinon les lectures pointeraient le
    défaut et ne verraient pas l'index déporté).

    `borrow=True` (verbes de **lecture** seulement) : dans une worktree liée SANS index propre — les index
    dérivés ne sont pas versionnés, `git worktree add` ne les emporte donc pas — on lit celui du répertoire
    de travail principal plutôt que de renvoyer « index absent » et de laisser l'appelant fouiller à
    l'aveugle. L'emprunt s'annonce sur stderr (fraîcheur : l'index du principal ignore le code de la
    worktree).

    Les verbes qui **écrivent** gardent `borrow=False` : emprunter en écriture reviendrait à écrire l'index
    de la feature dans le répertoire principal. Ce sont `build` **et `map`** (`build_repo_map` appelle
    `symbols.build`) — la règle est « le verbe écrit-il dans `index_dir` ? », pas « est-il nommé build ? ».
    `--out` explicite l'emporte sur tout et n'emprunte jamais (le plus spécifique gagne)."""
    root = roots.project_root(root_opt)
    if out_opt:
        return root, Path(out_opt), Config.load(root)
    index_dir = root / INDEX_DIRNAME
    if borrow and not (index_dir / INDEX_SENTINEL).is_file():
        main_root = roots.main_worktree_root(root)
        if main_root is not None and (main_root / INDEX_DIRNAME / INDEX_SENTINEL).is_file():
            _warn_borrow(main_root)
            index_dir = main_root / INDEX_DIRNAME
    return root, index_dir, Config.load(root)


def _emit(data: dict) -> int:
    """Émet le payload JSON sous **enveloppe uniforme** (P6, contrat inter-repos) : tout verbe de lecture
    porte `ok` (bool) et `schema_version`. `ok` défaut `True` ; un payload qui pose déjà `ok:false`
    (échec logique : entrée introuvable, index absent) l'emporte. `schema_version` vient TOUJOURS de la
    constante (négociation consommateur). **Code de retour** : les verbes JSON sortent **rc 0** — le succès
    logique se lit dans le corps (`ok`), pas dans rc (convention documentée dans schema-contract.md ; c'est
    déjà ce que fait le consommateur cockpit, qui parse le JSON quel que soit rc)."""
    payload = {"ok": True, **data, "schema_version": SCHEMA_VERSION}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def _cmd_build(a: argparse.Namespace) -> int:
    from codemap import rollup, symbols
    from codemap.core.pyast import clear_cache
    from codemap.graph import build as graph_build
    from codemap.graph import calls as graph_calls

    root, index_dir, cfg = _resolve(a.root, a.out)
    include = a.include or cfg.include
    clear_cache()  # borne la mémoire du cache d'AST à un build (le parse-once vit le temps du build)
    symbols.build(root, index_dir, engines=[cfg.engines], include=include, exclude=cfg.exclude)
    graph_build.generate(root, index_dir, cfg)
    # calls.jsonl (graphe d'exécution ordonné) : APRÈS symbols (résolution des callees) + graph (périmètre),
    # AVANT rollup. Reconstruction complète (résolution cross-fichier).
    calls_res = graph_calls.generate(root, index_dir, cfg)
    res = rollup.generate(root, index_dir, cfg, force=a.force)
    return _emit({"built": True, "root": str(root), "index": str(index_dir),
                  "calls": calls_res, "rollup": res})


def _cmd_check(a: argparse.Namespace) -> int:
    from codemap import query

    # PAS d'emprunt (ni de garde `needs_index`) : `check` est le diagnostic de l'index LOCAL. Répondre avec
    # celui du principal changerait de sujet — « tu n'as pas d'index ici » deviendrait un verdict vert sur
    # l'index d'un autre. Il porte déjà son `ok:false` « index absent » honnête.
    root, index_dir, cfg = _resolve(a.root, a.out)
    res = query.check(index_dir, root, cfg)
    _emit(res)
    return 0 if res.get("ok") else 1


def _cmd_map(a: argparse.Namespace) -> int:
    from codemap import render

    # PAS d'emprunt : `build_repo_map` appelle `symbols.build` — `map` ÉCRIT son index. Emprunter y
    # écrirait les symboles de la worktree dans le répertoire principal. Il n'en a de toute façon aucun
    # besoin : il bâtit ce qui lui manque (d'où l'absence de `needs_index` sur ce verbe).
    root, index_dir, cfg = _resolve(a.root, a.out)
    res = render.build_repo_map(root, index_dir=index_dir, engine=cfg.engines,
                                include=a.include or cfg.include,
                                max_files=a.max_files, max_per_file=a.max_per_file,
                                max_tokens=a.max_tokens)
    if res.get("rendered") is None:
        print("(aucun symbole indexé — repo vide, langage non couvert, ou extracteur absent)")
        return 0
    print(res["rendered"])
    return 0


def _cmd_where(a: argparse.Namespace) -> int:
    from codemap import query
    _, index_dir, _ = _resolve(a.root, a.out, borrow=True)
    return _emit(query.where(index_dir, a.intent, kind=a.kind, top_k=a.top_k, offset=a.offset))


def _cmd_callers(a: argparse.Namespace) -> int:
    _, index_dir, _ = _resolve(a.root, a.out, borrow=True)
    if a.transitive:  # maille SYMBOLE (graphe d'exécution calls.jsonl), pas le graphe d'imports
        from codemap import flow
        return _emit(flow.transitive_callers(index_dir, a.target, max_depth=a.depth))
    from codemap import query
    return _emit(query.callers(index_dir, a.target))


def _cmd_paths(a: argparse.Namespace) -> int:
    from codemap import flow
    _, index_dir, _ = _resolve(a.root, a.out, borrow=True)
    return _emit(flow.paths(index_dir, a.source, a.target, max_depth=a.depth))


def _cmd_imports(a: argparse.Namespace) -> int:
    from codemap import query
    _, index_dir, _ = _resolve(a.root, a.out, borrow=True)
    return _emit(query.imports(index_dir, a.target))


def _cmd_flow(a: argparse.Namespace) -> int:
    from codemap import flow
    _, index_dir, _ = _resolve(a.root, a.out, borrow=True)
    if a.list:
        return _emit(flow.list_operations(index_dir))
    if not a.entry:
        return _emit({"ok": False, "reason": "précise une opération, ou `--list` pour les découvrir"})
    res = flow.flow(index_dir, a.entry, max_depth=a.depth)
    if a.format == "mermaid":
        print(flow.to_mermaid(res))
        return 0 if res.get("ok") else 1
    return _emit(res)


def _cmd_subsystems(a: argparse.Namespace) -> int:
    from codemap import query
    _, index_dir, _ = _resolve(a.root, a.out, borrow=True)
    return _emit(query.subsystems(index_dir))


def _cmd_subsystem(a: argparse.Namespace) -> int:
    from codemap import query
    _, index_dir, _ = _resolve(a.root, a.out, borrow=True)
    return _emit(query.subsystem(index_dir, a.name, with_symbols=a.symbols))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="codemap", description="carte de code déterministe multi-langage")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    ap.add_argument("--schema-version", action=_SchemaVersionAction,
                    help="imprime la version du contrat de schéma (négociation consommateur) et sort")
    # `--root` partagé par TOUTES les sous-commandes (parent parser) → `codemap build --root .` marche
    # (forme naturelle), pas seulement `codemap --root . build`.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", help="racine du repo (défaut : repère .codemap.toml/.git depuis le cwd)")
    common.add_argument("--out", help="dossier d'index (défaut : <root>/.codemap) — build y écrit, "
                                      "les lectures y lisent")
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", parents=[common], help="(re)construit les index")
    b.add_argument("--include", nargs="*", help="globs POSIX d'inclusion (surcharge la config)")
    b.add_argument("--force", action="store_true", help="ignore le skip d'idempotence")
    b.set_defaults(func=_cmd_build)

    m = sub.add_parser("map", parents=[common], help="carte markdown portable (stdout)")
    m.add_argument("--include", nargs="*")
    m.add_argument("--max-files", type=int, default=60)
    m.add_argument("--max-per-file", type=int, default=14)
    m.add_argument("--max-tokens", type=int, default=None,
                   help="budget de tokens (~chars/4) : borne la carte pour l'injection prompt (troncature "
                        "signalée). Prime sur --max-files quand il mord plus tôt.")
    m.set_defaults(func=_cmd_map)

    # `needs_index=True` marque les verbes de LECTURE : ils requièrent un index déjà bâti. `main()` les
    # garde (message actionnable si l'index manque) — vs `build`/`map` qui bâtissent ou dégradent seuls.
    w = sub.add_parser("where", parents=[common], help="localise un symbole par intention")
    w.add_argument("intent")
    w.add_argument("--kind")
    w.add_argument("--top-k", type=int, default=5)
    w.add_argument("--offset", type=int, default=0, help="décalage de pagination (avec `total` renvoyé, "
                                                         "fin de la troncature silencieuse)")
    w.set_defaults(func=_cmd_where, needs_index=True)

    c = sub.add_parser("callers", parents=[common], help="qui appelle / importe une cible")
    c.add_argument("target")
    c.add_argument("--transitive", action="store_true",
                   help="callers TRANSITIFS au niveau symbole (graphe d'appels calls.jsonl) au lieu du "
                        "graphe d'imports fichier — analyse d'impact « qui atteint cette fonction »")
    c.add_argument("--depth", type=int, default=6, help="profondeur max du parcours transitif (défaut : 6)")
    c.set_defaults(func=_cmd_callers, needs_index=True)

    pa = sub.add_parser("paths", parents=[common], help="chemin d'appel le plus court A→B (graphe d'appels)")
    pa.add_argument("source", help="symbole de départ (nom, `file::qualname`, ou suffixe de fichier)")
    pa.add_argument("target", help="symbole d'arrivée")
    pa.add_argument("--depth", type=int, default=6, help="profondeur max du BFS (défaut : 6)")
    pa.set_defaults(func=_cmd_paths, needs_index=True)

    i = sub.add_parser("imports", parents=[common], help="ce qu'une cible importe")
    i.add_argument("target")
    i.set_defaults(func=_cmd_imports, needs_index=True)

    fl = sub.add_parser("flow", parents=[common], help="flot d'exécution d'une opération (BFS borné)")
    fl.add_argument("entry", nargs="?", help="nom d'opération ou id `file::qualname` (voir --list)")
    fl.add_argument("--list", action="store_true", help="liste les opérations (entry points) découvertes")
    fl.add_argument("--depth", type=int, default=6, help="profondeur max du BFS (défaut : 6)")
    fl.add_argument("--format", choices=["json", "mermaid"], default="json")
    fl.set_defaults(func=_cmd_flow, needs_index=True)

    ss = sub.add_parser("subsystems", parents=[common], help="vue d'altitude des sous-systèmes")
    ss.set_defaults(func=_cmd_subsystems, needs_index=True)

    s = sub.add_parser("subsystem", parents=[common], help="détail d'un sous-système")
    s.add_argument("name")
    s.add_argument("--symbols", action="store_true")
    s.set_defaults(func=_cmd_subsystem, needs_index=True)

    # `check` ne porte PAS `needs_index` : c'est lui qui diagnostique l'absence d'index, la garde de `main()`
    # le court-circuiterait avec un message moins précis.
    c = sub.add_parser("check", parents=[common], help="cohérence + fraîcheur de l'index")
    c.set_defaults(func=_cmd_check)

    return ap


def main(argv=None) -> int:
    global _borrow_warned
    _borrow_warned = False  # état par INVOCATION (et non par processus) : `main()` rappelé en test/in-process
    ap = build_parser()
    a = ap.parse_args(argv)
    # Garde index-absent pour les verbes de lecture : sans elle, `where` planterait (traceback
    # `load_symbols`) et `subsystems`/`callers`/`imports` renverraient un vide TROMPEUR (read_jsonl
    # rend `[]` sur fichier absent). On dégrade proprement : message actionnable, exit 0.
    # `symbols.jsonl` = marqueur « build a tourné » (tout `build` l'écrit).
    # (Ce commentaire affirmait « comme docs-map/front-map ». Retiré le 2026-08-01 : une assertion sur un
    # AUTRE repo que rien ne vérifie — elle était d'ailleurs fausse à l'écriture, les deux rendaient encore
    # un vide trompeur. La parité du socle est désormais MESURÉE, côté vault, par
    # `health.py::check_map_toolkit_parity` ; ce fichier ne parle plus que de ce qu'il peut prouver.)
    if getattr(a, "needs_index", False):
        root, index_dir, cfg = _resolve(a.root, a.out, borrow=True)
        if not (index_dir / "symbols.jsonl").is_file():
            from codemap.rollup import ENGINE
            return _emit({"ok": False, "reason": "index absent — lance `codemap build`",
                          "engine": ENGINE})
        # Fraîcheur : un index périmé se servait en SILENCE (2026-08-01). Point d'appel UNIQUE, ici :
        # l'index est déjà résolu et les 8 verbes de lecture y passent tous → une seule émission par
        # invocation, sans câbler verbe par verbe (ce qui dériverait au prochain verbe ajouté).
        # Index EMPRUNTÉ ⇒ on se tait : hacher le code de cette worktree contre le manifest du répertoire
        # principal rendrait tout le diff de la feature « périmé », par-dessus un avertissement qui dit
        # déjà exactement cela.
        if not _borrow_warned:
            from codemap import query
            _warn_stale(query.check(index_dir, root, cfg))
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
