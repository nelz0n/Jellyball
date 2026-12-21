<div align="center">

# Jellyball – nelz0n's fork

**[DarthBitBeard/Jellyball](https://github.com/DarthBitBeard/Jellyball) plus European football, Czech & Slovak
channels, a better guide, and the best work from the other forks.**

</div>

Jellyball finds live sports streams and presents them to Jellyfin as an M3U tuner + XMLTV guide. This fork is
what runs on my home server. Fixes that are useful to everyone go back upstream as pull requests; the rest stays
here. Upstream's documentation, which applies to everything below, is in the [main README](../README.md) and
[`Jellyball/README.md`](../Jellyball/README.md).

**Branch to use: [`local`](https://github.com/nelz0n/Jellyball/tree/local)** = upstream `master` + everything below.

## What's different

### Sent upstream (open pull requests)

| | Upstream PR |
| --- | --- |
| Opt-in **LaLiga, Bundesliga, Serie A, Ligue 1, UEFA Europa League and Conference League** (a club gets one channel per competition: "Real Madrid", "Real Madrid (Champions League)") | [#83](https://github.com/DarthBitBeard/Jellyball/pull/83) |
| Guide entries name the game ("Chicago Bulls at Miami Heat" instead of "Miami Heat Scheduled Event") and mark it as **Sports** | [#84](https://github.com/DarthBitBeard/Jellyball/pull/84) |
| A second guide refresh once Jellyfin's **one-hour XMLTV cache** has expired, so new channels don't stay empty for a day | [#85](https://github.com/DarthBitBeard/Jellyball/pull/85) |
| **DaddyLive works again**: its default player sits behind Cloudflare Turnstile, so Jellyball uses the page's Player 4 | [#87](https://github.com/DarthBitBeard/Jellyball/pull/87) |

### Taken from other forks (original authors kept)

- **[Ljtruman](https://github.com/Ljtruman/Jellyball)**:
  - *Channels Between Games*: team channels listed always, on game day, or around the game;
  - **Formula 1** (every session, overruns recorded to the end);
  - DaddyLive token renewal;
  - search throttling while a schedule lookup fails.
  - Our follow-ups went back to him as PRs [#1](https://github.com/Ljtruman/Jellyball/pull/1), [#2](https://github.com/Ljtruman/Jellyball/pull/2) and [#3](https://github.com/Ljtruman/Jellyball/pull/3).
- **[markdid](https://github.com/markdid/Jellyball)**:
  - **on-demand mode**: channels sleep until Jellyfin tunes in or a recording is due, and Chromium closes when idle;
  - Multi-View with **Intel Quick Sync**, plus an automatic Multi-View channel built from the channels you just watched;
  - commercial-break markers for recordings.

### Only in this fork

- **Czech & Slovak Sports** channel group:
  - channels: ČT sport, Sport1/2, Canal+ Sport 1–8, Nova Sport 1–6, Oneplay Sport 1–4, Premier Sport 1–3, Eurosport 1/2 CZ, JOJ Šport, STVR Šport, Prima Sport, Golf Channel;
  - each one matches only its own listing (not Germany's Sport1 or Serbia's Arena Sport).
- **Česká televize** provider: the official, free (in the Czech Republic) iVysílání stream for ČT sport, ČT1, ČT2 and ČT24, up to 1080p.
- **External XMLTV guides** (`EXTERNAL_XMLTV_URLS`) for always-live channels the built-in schedule doesn't cover:
  - the Czech/Slovak channels match the public epgshare01 CZ/SK guides directly;
  - the UK Sky Sports, TNT Sports and Premier Sports channels are mapped to the UK and Irish guides.
- **Square programme images** (`/logo/<channel>.png`): clients crop a programme image to a square, so wide logos ("CANAL+ SPORT") no longer turn into "NAL SPO". Channels without a logo take the external guide's icon.
- **Stable channel numbers** (`CHANNEL_NUMBERS=1`) that keep the groups together:
  - 100s Czech & Slovak, 200s UK, 300s US, 400s motorsport, then a block per league.
- **Game day from the morning** (`LISTING_DAY_START_HOUR=6`): a US game at 01:30 in Europe is listed the evening before.
- ABC/CBS/NBC/FOX are listed only on days they carry a game.
- Slovak in the stream-language preferences; "CZ"/"SK" listings recognised as Czech/Slovak.

## Settings added by this fork

| Variable | Default | |
| --- | --- | --- |
| `EXTERNAL_XMLTV_URLS` | *(empty)* | Comma-separated XMLTV guides (plain or gzip), matched by tvg-id |
| `EXTERNAL_XMLTV_REFRESH_SECONDS` | `21600` | How often they are downloaded again |
| `JELLYFIN_XMLTV_FOLLOW_UP_SECONDS` | `3720` | Follow-up guide refresh after Jellyfin's XMLTV cache expires (`0` = off) |
| `DADDYLIVE_PLAYERS` | `player,stream` | DaddyLive players to try, in order |
| `LISTING_DAY_START_HOUR` | `0` | Hour at which a "game day" starts |
| `CHANNEL_NUMBERS` | `0` | `1` = tvg-chno per channel group |
| `ON_DEMAND_MODE`, `MULTIVIEW_AUTO_GRID`, `MULTIVIEW_AUTO_GRID_PANES` | `0`, `0`, `2` | from markdid's fork |

I run it with `ON_DEMAND_MODE=1`, `MULTIVIEW_HWACCEL=qsv`, `MULTIVIEW_AUTO_GRID=1`, `MULTIVIEW_AUTO_GRID_PANES=4`,
`STREAM_LANGUAGES=eng,ces,slk`, `LISTING_DAY_START_HOUR=6`, `CHANNEL_NUMBERS=1` and the epgshare01 CZ1, SK1, UK1
and IE1 guides in `EXTERNAL_XMLTV_URLS`.

## Build

```bash
git clone -b local https://github.com/nelz0n/Jellyball.git
cd Jellyball/Jellyball && docker build -t jellyball:local .
```

Then use the image in place of `ghcr.io/darthbitbeard/jellyball` in upstream's `docker-compose.yml`. Tests:
`fork/tools/test.sh` (runs the unit suite inside the image), lint: `cd Jellyball && ruff check .`.

## Credits and disclaimer

Jellyball is by [DarthBitBeard](https://github.com/DarthBitBeard), MIT licensed; ported work keeps its authors
([Ljtruman](https://github.com/Ljtruman), [markdid](https://github.com/markdid)). As upstream says: Jellyball hosts,
stores and distributes no media. It finds and relays streams that third-party sites publish. You are responsible
for making sure your use complies with the laws of your country and the terms of the services involved.
