# code-map

> A **deterministic, multi-language, agent-queryable map of a codebase** (Python + TypeScript/TSX)
> — so answers are grounded in an index instead of blind grep archaeology.

**Status: pre-1.0** — extraction is being hardened one tool at a time (see [`CHANGELOG`](./CHANGELOG.md)).

A **standalone** CLI: no service, no network, no daemon. It reads a repository and writes JSONL indexes.
It is built to be dropped into any repo an AI coding agent works on, so the agent can query what the code
**actually is** before writing, rather than reconstructing it from memory.

## What this is *not*

- **Not a linter or a type checker.** It reports structure, never correctness. Keep your `ruff`/`mypy`.
- **Not a semantic index or a language server.** Resolution is lexical and bounded, not type-aware. If you
  need rename-safe refactoring, use an LSP.
- **Not a service.** There is no server, no port, no telemetry. It writes files and exits.
- **It never edits your code.** Every verb is read-only except `build`, which writes only under the index
  directory.
- **Not a design-system index** (see [`front-map`](https://github.com/Avadis7860/front-map)) **and not a
  prose index** (see [`docs-map`](https://github.com/Avadis7860/docs-map)). Those model things this one
  deliberately does not.

## Verbs

| Verb | Purpose |
|---|---|
| `codemap build [--root R]` | (re)build the indexes (symbols + graph + rollup), incremental by hash |
| `codemap map [--root R]` | render a portable markdown map of a repo (ready to paste into a prompt) |
| `codemap subsystems` | altitude view: subsystems, counts, dependencies |
| `codemap subsystem <name> [--symbols]` | detail of one subsystem |
| `codemap where <intent>` | locate a symbol by intent (bounded lexical ranking) |
| `codemap callers <target>` | who calls or imports a target |
| `codemap imports <target>` | what a target imports |
| `codemap flow <operation> [--format mermaid] [--depth N]` | **execution flow** of an operation (bounded BFS over the call graph) |
| `codemap flow --list` | auto-discovered operations (entry points: API routes + CLI verbs) |
| `codemap paths <source> <target> [--depth N]` | shortest call path A→B (BFS over the graph) |
| `codemap check` | index consistency and freshness (re-hashes sources, reports what is stale) |

## Principles

- **Stdlib-pure core** (Python via `ast`): no mandatory dependency, so it installs anywhere, offline, with
  no compilation. **TypeScript** support (via `tree-sitter`, pre-built wheels) is an **optional extra**;
  when it is absent the TS map is empty and the tool says so — it never errors out.
- **One unified `symbols.jsonl` schema** across Python and TypeScript: a single contract, one extractor per
  language (`ast-py-v1`, `tree-sitter-ts-v1`), swappable without touching anything else.
- **Freshness by content hash, never mtime**: the index is incremental and idempotent — unchanged sources
  are skipped. Deterministic across operating systems (newlines normalised — see
  [`docs/multi-os.md`](./docs/multi-os.md)).
- **Cascading indexes**: `symbols.jsonl` (per symbol, local cache) → `scripts.jsonl` (per file: imports,
  wiring, lifecycle) → `code-map.jsonl` (per subsystem, which **references** the lower levels instead of
  copying them). The contract is frozen: [`docs/schema-contract.md`](./docs/schema-contract.md).
- **No silent truncation**: every bound the tool applies is reported, so a partial answer never reads like
  a complete one.
- **Generic by configuration**: scope, subsystem partitioning and non-import wiring are declared in a
  [`.codemap.toml`](./.codemap.toml) at the root of the target repo (generic defaults if absent). No
  hardcoded paths, nothing specific to any one project.

## Install

```bash
pip install -e .            # Python-only core, zero dependencies
pip install -e '.[ts]'      # + TypeScript/TSX extraction (tree-sitter)
pip install -e '.[dev]'     # + pytest / ruff / mypy
```

Root resolution is generic: pass `--root <path>`, or let it walk up from the current directory to the
nearest marker (`.codemap.toml` or `.git/`). It works on any repository, not just this one.

## Architecture

See [`docs/architecture.md`](./docs/architecture.md) (layers),
[`docs/schema-contract.md`](./docs/schema-contract.md) (frozen schemas) and
[`docs/weak-points.md`](./docs/weak-points.md) (known debt and the fixes decided for it).

## Licence

**Apache-2.0** — see [`LICENSE`](./LICENSE) and [`NOTICE`](./NOTICE).

Installation, use, modification and redistribution are granted, including for commercial use. Section 6
grants no rights over the **name**; the patent clause (section 3) grants the patents needed to use the
work and terminates automatically for anyone who sues the project for patent infringement.
