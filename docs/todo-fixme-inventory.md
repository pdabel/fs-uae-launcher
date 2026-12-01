# TODO and FIXME Inventory

This file records a review of tracked `TODO` and `FIXME` markers. The
current snapshot is below; the detailed earlier review is linked from Git
history.

## Completed cleanup

- **Priority 1:** Removed stale comments, unused smoothing and stretching
  methods, an obsolete filename-validation no-op, and other dead code.
  Reused `Amiga.MAX_FLOPPY_DRIVES` and preserved compatibility-sensitive
  environment variables and legacy architecture notes.
- **Priority 2:** Explicit main and extension Kickstart paths now resolve
  ROM SHA-1 metadata, using the ROM-aware checksum path for Cloanto ROMs.
  Internal ROM and URL values retain their special forms; unavailable local
  files leave an empty checksum and are logged.
- **CD checksums (WP1):** Resolve missing checksums off the UI thread, reuse
  valid cached results, and prevent stale results from replacing ejected or
  changed media. Starting, saving and hosting wait for pending checksums.
- **Archive streams (WP2):** Handle odd-sized and short word-swapped reads
  and distinguish archive-looking directories from actual archives.
- **Priority 5 and T1–T11:** Triaged the remaining source markers and
  completed the resulting implementation tasks. The
  [implementation plan](fixme-implementation-plan.md) records the fixes,
  linked PRs and reasons for not implementing other suggestions. Floppy
  extension centralization was completed in T7.

The completed stack was integrated into `main` by
[#203](https://github.com/pdabel/fs-uae-launcher/pull/203).

## Current snapshot

- **Baseline:** `main` at `4eab577e706c7f0a1b72fe4c0a3e17ec8548b7d7`, checked 2026-12-01.
- **Tracked matching lines:** 11 (7 `FIXME`, 4 `TODO`) in 7 files.
- **Source:** `git grep -n -I -E '\b(TODO|FIXME)\b' 4eab577e706c7f0a1b72fe4c0a3e17ec8548b7d7 -- ':!docs/todo-fixme-inventory.md' ':!docs/fixme-implementation-plan.md'`.
- **Intentionally excluded:** untracked files, binaries excluded by `git grep -I`, dependency/environment directories such as `venv-*`, this inventory and `fixme-implementation-plan.md`.

All matches in this snapshot are in documentation, agent instructions or
the historical changelog, not application source. References in documents
are not necessarily implementation tasks; inspect them before acting.

| File | Lines | Context |
|---|---|---|
| [`.github/copilot-instructions.md`](../.github/copilot-instructions.md#L16) | 16 | Link to the Python/dependency modernization queue |
| [`AGENTS.md`](../AGENTS.md#L16) | 16 | Copy of the same queue link |
| [`ChangeLog`](../ChangeLog#L124) | 124, 126 | Historical changelog notes |
| [`README`](../README#L102) | 102 | Link to the Python/dependency modernization queue |
| [`docs/dead-code-cleanup.md`](dead-code-cleanup.md#L3) | 3 | Heading describing this cleanup stack |
| [`docs/netplay-go-server-design.md`](netplay-go-server-design.md#L88) | 88, 199, 343, 562 | Discussion of earlier client and server behavior |
| [`docs/python-dependency-modernization.md`](python-dependency-modernization.md#L1) | 1 | Title of the separate modernization queue |

## Historical review and deferred ideas

The initial 2026-11-23 review found 233 `FIXME` and 7 `TODO` matching
lines, including documentation and history; 225 `FIXME` and 3 `TODO`
matches were in source. The later Priority 5 snapshot recorded 25 source
markers for T1–T11, now complete. The
[original detailed review and triage entries](https://github.com/pdabel/fs-uae-launcher/blob/4eab577e706c7f0a1b72fe4c0a3e17ec8548b7d7/docs/todo-fixme-inventory.md)
are preserved in Git history. Its recommendations and line links describe
earlier snapshots, not a current work queue.

The original review raised broader ideas that were not accepted as part of
the marker cleanup. They need a separate requirements decision and fresh
investigation before implementation:

- **Hardware defaults and validation:** Earlier questions about emulator
  values and devices were speculative and lacked a failing case. The unused
  display-mode switching code, including its hard-coded refresh-rate
  override, was removed in T11.
- **WHDLoad semicolons:** Triage found that the game database uses `;` as a
  command separator and found no entry containing `;` inside a WHDLoad
  `CONFIG` value. Revisit only with a concrete case or changed requirements.
- **Snapshots and game-change metadata:** These were feature proposals
  without an agreed UI or storage design, not confirmed cleanup defects.
- **Scan-completion thread boundary and other architectural changes:** The
  earlier review proposed follow-up investigation. It is not evidence that
  a particular fix is required; establish the current behavior and
  requirements separately.

The [Python and dependency modernization queue](python-dependency-modernization.md)
is maintained separately and was not completed by this cleanup.
