# CLAUDE.md – nelz0n/Jellyball (fork)

Instructions for Claude Code sessions in this repository. The fork is **public**: never commit secrets, host
names, IP addresses or other private details of the install that runs it.

## What this repository is

- A fork of [DarthBitBeard/Jellyball](https://github.com/DarthBitBeard/Jellyball) (upstream, default branch
  `master`). Remotes: `origin` = this fork, `upstream` = DarthBitBeard. Other forks we took work from are added as
  remotes too (`Ljtruman`, `markdid`, `arnaurf`).
- **`local` is the product**: upstream `master` plus every branch below, merged. The owner's instance runs an image
  built from `local` (`jellyball:local`); how and where it is deployed is documented outside this repository.
- The fork's own README is [`.github/README.md`](.github/README.md) (GitHub shows it in place of the root
  `README.md`, which stays upstream's, so upstream merges never conflict on it).

## Branches

One feature per branch. A branch meant for upstream starts from `upstream/master` and contains only that feature.

| Branch | What | Where it goes |
| --- | --- | --- |
| `feat/european-soccer-leagues` | opt-in LaLiga, Bundesliga, Serie A, Ligue 1, Europa & Conference League | upstream PR #83 |
| `feat/guide-game-names` | ESPN game names + Sports category in the guide | upstream PR #84 |
| `fix/jellyfin-xmltv-cache` | follow-up guide refresh after Jellyfin's 1 h XMLTV cache | upstream PR #85 |
| `up/daddylive-player4` | DaddyLive Player 4 (no Turnstile), ported to upstream's provider | upstream PR #87 |
| `feat/channel-listing` | Ljtruman's "Channels Between Games" (his PR #72, his commits) | not ours to PR |
| `port/daddylive`, `port/f1` | Ljtruman's DaddyLive fixes, F1 + overrun + lookup throttle (his commits) | not ours to PR |
| `port/on-demand` | markdid's on-demand mode, QSV/auto Multi-View, recording breaks (his commits) | not ours to PR |
| `lj/*` | our fixes on top of Ljtruman's `main` | Ljtruman PRs #1, #2, #3 |
| `fix/daddylive-player4` | the Player 4 fix on top of `port/daddylive` | in `local` |
| `feat/network-listing` | ABC/CBS/NBC/FOX listed only on days they carry a game | in `local` (Ljtruman PR #2) |
| `feat/cz-sk-sports` | Czech & Slovak channel group, **Česká televize** provider, `EXTERNAL_XMLTV_URLS`, UK guide aliases, Slovak + CZ/SK language markers | **private** |
| `feat/guide-logos` | square programme images (`/logo/<channel>.png`), channel icons from external guides | private for now |
| `feat/listing-day-start` | `LISTING_DAY_START_HOUR` | private for now |
| `feat/channel-numbers` | `CHANNEL_NUMBERS` (tvg-chno per group) | private for now |
| `fork/docs` | this file, `.github/README.md`, `fork/tools/` | fork only |

### Decisions by the owner

- **Never open a PR** (upstream or another fork) for `feat/cz-sk-sports` (CZ/SK group, ČT provider, external
  guides). "Private for now" branches: ask before offering them anywhere.
- Opening any PR, and switching the live instance to a new image, needs the owner's OK in the session. Ported work
  keeps its original authors (cherry-pick, never squash someone else's commits into ours).
- Do **not** build anything that solves or evades anti-bot checks (Cloudflare Turnstile, CAPTCHAs, stealth
  browsers). Using another player or mirror that a site itself offers is fine; bypassing its protection is not.
- Commits: `nelz0n <72416275+nelz0n@users.noreply.github.com>` (repo-local git config) with the
  `Co-Authored-By` trailer. PR bodies end with the Claude Code line.

## Working on it

```bash
git fetch --all
fork/tools/test.sh                              # full unit suite inside the published image
fork/tools/test.sh test_cz_sk_sports -v         # one module
(cd Jellyball && uvx ruff check .)              # lint (CI runs the same)
```

- Every user-visible change gets a `changelog.d/<slug>.<type>.md` fragment (`Jellyball/tools/changelog.py check`).
- After **every merge** run the full suite: conflict resolutions have silently dropped imports before.
- Tests that read the clock must pin it (an F1 test broke when the real date passed its fixture weekend).
- `fork/tools/make_seeds.py` builds opt-in league seeds from saved ESPN team directories;
  `fork/tools/dump_terms.py` prints every opt-in team's search terms (compare before/after a seed change: no
  existing team's terms may change).

### Updating from upstream

Merge, don't rebuild: `local` carries hand-resolved merge conflicts that a fresh
`git reset --hard upstream/master && git merge …` would ask for again.

```bash
git checkout local && git merge upstream/master     # resolve, then full suite
git checkout <feature> && git rebase upstream/master # for branches with an open upstream PR
git checkout local && git merge <feature>
git push origin local <feature>
```

Once an upstream PR is merged, its branch stops mattering: upstream `master` brings the change.

## Things learned the hard way

- **Jellyfin keeps a downloaded XMLTV file for 1 hour**; a guide refresh inside that hour re-reads it (that is
  what `fix/jellyfin-xmltv-cache` works around). Jellyfin deletes a channel that leaves the playlist and recreates
  it with the **same id** when it comes back (id = tuner + tvg-id), so favourites survive; tvg-chno is display
  order only. Never change an existing channel's tvg-id.
- **ESPN ids are per sport**: CFL "83" is Montreal, soccer "83" is Barcelona.
- **Channel terms match word-bounded substrings**: "sport 1 cz" also matches "Premier Sport 1 CZ" unless excluded
  (`_DISALLOWED_CHANNEL_SUBSTRINGS`). Check new terms against real listing names (iptv-org + provider indexes).
- **Language filter**: a listing marked with a language the viewer didn't pick is skipped; Czech/Slovak listings
  need `ces`/`slk` in `STREAM_LANGUAGES` (and `slk` had to be added to the language table).
- **DaddyLive**: Player 1/"hub"/"watch" sit behind Cloudflare Turnstile since 12/2026; Player 4 (`/player/`)
  works. The index moved from `dlhd.pk` to `dlstreams.pk`.
- **Česká televize**: `api.ceskatelevize.cz/video/v1/playlist-live/v1/stream-data/channel/CH_4` (ČT sport) gives an
  HLS URL without DRM, about an hour valid and bound to the requesting IP; free inside the Czech Republic.
- **Stream candidates**: `quality` is a dict the engine fills; a provider must not set it.
- **www.sms.cz** (epgshare01's CZ/SK icons) refuses modern TLS ("dh key too small"); its HTTP works.
- **curl with `-u` and `-w '%{redirect_url}'` prints the password** in the URL. Pass credentials with `-K -`
  and never print redirect URLs of authenticated requests.
