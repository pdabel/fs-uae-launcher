Thanks, you're right: untagged digests are clutter, and a failed release would leave images nobody could find. The push-by-digest is gone (a3918048).

The release now runs like this:

1. The release commit is resolved once, at the start.
2. Early checks (empty branch or tag, or a tag that already exists on another commit) stop the run before anything is built.
3. Everything is built from that commit.
4. The container is pushed as `<version>` only.
5. The Git tag is created or verified.
6. `publish-container` re-checks the tag, then points `latest` at the `<version>` image (an exact copy, so same digest).
7. The assets are uploaded.

`latest` waits because it's the tag people pull, so it should move only once the release is confirmed.

One edge case remains: if someone creates the Git tag on another commit during the build, `<version>` is left in GHCR without a matching release. `latest` is not affected, it's rare, and it's easy to fix by hand.

CI is unchanged: `edge` from main, nothing pushed on PRs. I left out `pr-<number>` images since PRs publish nothing today. Pruning old images is left for a later PR, as you suggested.
