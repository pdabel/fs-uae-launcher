# Generic download timeouts and partial-file cleanup

## Agent handoff

Implement, test, and document one change to the generic `Downloader` in
[`fsgs/download.py`](../fsgs/download.py). Give both streamed HTTP requests
finite connect and read timeouts. Stage every cache and install write covered
by this plan so a failed request, copy, validation, or publish leaves no new
partial file when the filesystem allows cleanup. Preserve valid files that
were present before the operation.

This plan was checked against `main` at `80621a06`. Confirm the paths and
callers against the implementation base before editing. Read [AGENTS.md](../AGENTS.md)
and the repository's [planning](../.github/skills/fsl-planning/SKILL.md),
[structure](../.github/skills/fsl-structure/SKILL.md), and
[testing](../.github/skills/fsl-testing/SKILL.md) skills. Use a branch from
`origin/main`, such as `fix/downloader-timeouts-cleanup`, and preserve any
unrelated working-tree edits. The phases below are sequential and can be
delivered in one commit. Each phase names the evidence to return to the
reviewer.

## Evidence and boundaries

- A synthetic streamed response yielded part of a file and then raised
  `requests.exceptions.ConnectionError`. Both `cache_file_from_url()` and
  the network branch of `install_file_by_sha1()` closed the response. Each
  call omitted the `timeout` argument and left one new `.partial.<uuid>`
  file. Neither published a final file in this check.
- `cache_data()` stages a write and accepts a concurrent cache entry after
  a failed rename. The return can bypass cleanup. `install_file_from_url()`
  and the SHA-1 plugin branch use a fixed `.partial` name. The SHA-1 cache
  hit currently copies directly to the destination, so a copy failure can
  change the destination before the operation fails.
- [`fsgs/imagecache.py`](../fsgs/imagecache.py) already handles artwork with
  connect/read timeouts and cleanup. Use it as a reference. This task is
  confined to `fsgs/download.py`, new focused tests, and the documentation
  updates below. Keep the artwork loader, netplay, and GUI threading as
  they are. The separate `DownloadTermsTask` requests in
  [`launcher/ui/download.py`](../launcher/ui/download.py#L243) and the
  archive extraction and materialization code in
  [`fsgs/FSGameSystemContext.py`](../fsgs/FSGameSystemContext.py#L203) can
  be addressed independently.

### Callers and behavior to preserve

| Entry point | Current contract to preserve |
| --- | --- |
| `cache_file_from_url(url, download=True, auth=None)` | Cache key is the URL-derived UUID. A hit returns the path and touches it even in offline mode. A miss with `download=False` returns `None`. Only a network miss checks offline mode. Pass `auth` unchanged to Requests for [Locker downloads](../fsgs/ogd/locker.py#L20). The [URL resolver](../fsgs/FSGameSystemContext.py#L138) uses the cache-only probe before handling license terms. |
| `cache_data(data)` | Cache key is the SHA-1 of the bytes. On a hit, keep the existing entry. This caches extracted game archive files in the [game-system context](../fsgs/FSGameSystemContext.py#L239). Return `None` on success, including when a concurrent writer has already produced the cache entry. |
| `install_file_from_url(url, path)` | Fetch or reuse the URL cache, then copy it to the requested path and return `None`. The [Amiga launch handler](../fsgs/amiga/launchhandler.py#L493) uses this for URL-backed hard drives. |
| `install_file_by_sha1(sha1, name, path)` | Use a plugin file first, then the SHA-1 cache, then HTTP. Verify plugin and downloaded bytes before publishing. A plugin hash mismatch is an error. A local hit works offline. Preserve the cache-hit timestamp update and return `None` on success. [WHDLoad support files](../fsgs/amiga/launchhandler.py#L962) use this path. |
| `check_terms_accepted()` and `set_terms_accepted()` | Preserve the marker files, cache keys, and caller behavior. |

## Phase 1. Bound the HTTP reads

1. Use one module-level timeout tuple in `fsgs/download.py`. Use **5 seconds
   to connect and 30 seconds of read inactivity**, matching the values in
   `fsgs/imagecache.py`. A read inactivity limit permits a large archive to
   continue downloading while data arrives. [Requests timeout semantics](https://requests.readthedocs.io/en/latest/user/advanced/#timeouts)
2. Pass the tuple as `timeout=` to both `requests.get()` calls. Preserve
   `stream=True`, the URL method's `auth=auth`, the existing
   `raise_for_status()`, and binary chunked reads. Keep the existing chunk
   size of 65,536 bytes. Keep response closure guaranteed after a response
   has been acquired, including on a bad status or iterator error.
3. Propagate connection, HTTP, and streaming errors to the current caller.
   Cleanup must cover all failures that occur after staging starts. In the
   installed Requests 2.34.2, `Response.iter_content()` can wrap an
   underlying read timeout as `requests.exceptions.ConnectionError`, so a
   handler limited to `ReadTimeout` would miss the real streaming failure.
   Let callers decide when to retry. Keep this change within the existing
   worker paths and request flow.

Report which calls gained the timeout and how error and response-close
behavior was verified.

## Phase 2. Stage and publish files safely

1. Keep the staging logic private to `fsgs/download.py`. A small context
   manager or equally short local routine can give each write its own
   sibling path with a UUID and remove that path when the operation exits.
   Create parent directories idempotently where needed. Keep the final
   filename absent or at its previous contents while a transfer or copy
   is in progress.
2. Close all file handles, finish any applicable hash check, and publish
   the complete file with `os.replace()`. Stage beside the corresponding
   final file so the replacement stays on the same filesystem. This
   preserves the Unix overwrite behavior and gives successful installs the
   same replacement semantics across platforms.
   [Python 3.12 `os.replace()`](https://docs.python.org/3.12/library/os.html#os.replace)
3. Cover the following paths. Install steps can use the same private
   staging rule with their existing copy operation.

   | Path | Order and failure outcome |
   | --- | --- |
   | URL HTTP cache | Stream into a sibling of the URL cache path. Publish after a complete read and file close. If the stream, write, or publish fails, remove the staging file and leave any existing final file intact. |
   | `cache_data()` | Stage the input bytes beside the SHA-1 cache path. Preserve success if another writer publishes that same SHA-1 cache entry first. Remove the current attempt's staging file even when the other writer wins. If publishing fails and there is no final entry, keep the error visible. |
   | Install from a URL, the SHA-1 cache, or a plugin | Copy or stream to a unique destination sibling and publish it after the copy. In the plugin branch, compute the SHA-1 using the same bytes being staged and check it before publication. A plugin mismatch still stops that operation. |
   | SHA-1 HTTP install | Stream to a destination sibling while computing SHA-1. After verification, copy to a separate cache sibling and publish the verified cache file. Then publish the staged destination. If cache publication fails, surface the error and preserve the old destination. If destination publication fails after the cache was published, keep the verified cache entry available for the next attempt. Clean both siblings as applicable. |

4. Remove only the staging files created by the current attempt. An
   already-removed path is normal. If the OS refuses cleanup, leave the
   original failure available to the caller and log a concise diagnostic
   without credentials or a raw request URL. Keep existing cache data and
   avoid deleting prior attempts' files since another worker may own them.
5. Preserve public method signatures, return values, offline checks,
   cache key derivation, source selection order, and SHA-1 integrity checks.
   The stage-and-replace behavior is per file. Keep the two destinations
   in the SHA-1 flow independent so a verified cache remains reusable
   after a later install error.

Report which branches now stage writes and which complete files survive
each failure point.

## Phase 3. Add regression tests and finish the handoff

Add `test_download.py` under [fsgs/tests](../fsgs/tests/) using pytest's
`tmp_path` and `monkeypatch` or the repository's existing mock patterns. Use real
synthetic bytes in disposable directories. Mock `fsgs.download.requests.get`,
the offline setting, and `PluginManager.instance()` where applicable.
Point the cache resolver at the test directory, and leave the real
filesystem operations in place except when injecting a specific failure.
Use synthetic auth values and an `.invalid` URL with the HTTP call mocked.
For optional local integration only, use a disposable listener on
`127.0.0.1`. Production services, credentials and user cache files are
outside the test boundary.

Group cases that share a setup. Verify results through public `Downloader`
entry points so the tests survive a change to the staging helper.

| Case | Assertions |
| --- | --- |
| Successful URL miss and SHA-1 HTTP install | Both HTTP calls get `stream=True` and the chosen timeout tuple. The URL flow passes the supplied auth. Verify response closure, exact final bytes, correct cache or destination location, and zero leftover staging files. |
| Stream fails after yielding bytes | Parameterize both network paths. Yield a chunk and raise `requests.exceptions.ConnectionError`. Confirm closure, propagation, an unchanged existing destination if applicable, and no new cache entry or staging file. Retry with a successful response and verify complete bytes are published. |
| Request cannot open or HTTP status fails | A connect timeout publishes nothing. A response rejected by `raise_for_status()` is closed and publishes nothing. Neither failure leaves a staging file. |
| Cache-only and offline paths | A cache hit is used and touched even offline. `download=False` returns `None` on a miss. A network miss with downloading enabled raises `OfflineModeException` when offline. Verify that these paths never call HTTP. |
| Plugin and download hash mismatch | The existing integrity error reaches the caller. No bad cache entry or destination is published. An existing destination survives. The plugin mismatch causes no network fallback. |
| Local install copy fails partway | Parameterize the URL-cache and SHA-1-cache installs. Patch `shutil.copy` to write a prefix into the supplied staging path and then raise `OSError`. Verify the old destination and cache bytes are intact and the staging file is gone. |
| SHA-1 HTTP publish fails | Inject failure at cache publication and at destination publication as separate cases. In both cases preserve any previous destination and clean both staging directories. Keep the complete, verified cache entry when only the destination publish fails. |
| In-memory cache write and collision | Verify that successful `cache_data()` writes the expected content and that a simulated competing writer publishing the same SHA-1 leaves one valid final file and no orphaned staging file. Use controlled mocks or synchronization events instead of sleeps. |

Use the repository environment and run these checks from the root.

```sh
venv/bin/python -m pytest -q fsgs/tests/test_download.py fsgs/tests/test_imagecache.py fsgs/tests/test_archive.py
venv/bin/black --check .
venv/bin/ruff check
venv/bin/mypy
QT_QPA_PLATFORM=offscreen venv/bin/python -W default::DeprecationWarning -m pytest fsbc fstd fspy fsgs/tests fsbuild/tests launcher/netplay launcher/server/tests launcher/tests
git diff --check
```

The full suite uses disposable loopback netplay fixtures. If the environment
blocks them, report the exact limitation and the results of the focused
tests separately. Use the documented
[offscreen Qt suite](architecture.md#tests) if launch UI is touched in an
approved extension to the task.

### Completion checklist

- [ ] Both generic stream calls have finite connect and read timeouts.
- [ ] All covered writes stage beside their final path. Failure tests
      verify cleanup and preservation of valid files at both destinations.
- [ ] Offline, auth, SHA-1 validation, cache hits, and error propagation
      keep their existing contracts.
- [ ] The focused suite and applicable repository checks pass. The handoff
      lists exact commands, outcomes, and any checks the environment blocked.
- [ ] Update the [README](../README) with a brief note on download recovery.
      Record the fix in the [cleanup log](dead-code-cleanup.md). Keep the
      plan's link current while the work is open, and retire the plan once
      the implementation has landed and its regression coverage is in place.
