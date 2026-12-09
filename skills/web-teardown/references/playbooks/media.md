# Media playbook

Users of a media product browse a catalogue, press play, seek, change captions and resume later.
The page is mostly a way to choose and a **player** (the code that fetches, decodes and shows the
media). The textbook design is GreatFrontEnd's "Video Streaming (Netflix)".

## Contents

- Signals
- Defining constraints
- Non-functional demands
- Decisions
- Architecture, data model and interface
- Deep dives
- Where makers publish

## Signals

The markers `design/product.md` scores for `media`. Confirm each against its anchors before part 1
leans on it.

| Marker | Weight | What it sees | Confirm by hand |
|---|---|---|---|
| `media-element` | 3 | the feature "play video" or "play audio": a `video` or `audio` element in a rendered page | it is the content, not a muted decorative loop; an embedded iframe ("play embedded video") does not count |
| `manifest` | 4 | a request on a page's first load whose address ends `.m3u8` or `.mpd` (a query may follow), or a `media-manifest` item: one a load or a journey step fetched, by its address or content type | it belongs to the player on that page; one asked for only after a click needs a play step |
| `player` | 3 | a stack-and-hosting item whose name matches hls.js, Shaka, Video.js, dash.js, Plyr, JW Player, Flowplayer or Mux, or a class or tag holding `video-js`, `plyr`, `jwplayer`, `shaka-video`, `mux-player` | the player plays on this site; "Mux" may be named as analytics on its own |
| `video-technology` | 1 | an item fingerprinted in the "Video players" category | a hosted embed or a player the product is built on |
| `media-jsonld` | 2 | `VideoObject`, `MusicRecording`, `PodcastEpisode` or `Movie` structured data | the item is the page's subject |
| `watch-address` | 2 | a kind of address holding `/watch`, `/video(s)`, `/listen` or `/episode(s)`, even one only linked | the run opened one |

The draft cannot score these; look for them yourself:

- **A manifest or segments after play:** walk a play journey; its manifests become
  `media-manifest` items, its segments stay in `inspect timeline <step>`.
- **A player the fingerprints miss** (they have no hls.js or dash.js rule): `inspect code
  <script> --find Hls.isSupported`, `--find shaka.Player`, `--find dashjs`.
- **A hosted embed** (`design/features.md`, "play embedded video"), or **audio made in script**
  with no element (`--find "new Audio("`).

## Defining constraints

Pick at most two, each with the run's numbers ([report.md](../report.md), "3. Defining
constraints").

1. **Playback must not stop while the network changes.** It needs a buffer and several encodings
   to switch between. *Measure:* media requests and bytes per play step.
2. **Pressing play should show a frame at once.** Player code, manifest, license and first segment
   may queue. *Measure:* player bytes, media bytes before a click, the play step's calls.
3. **Licensed content is encrypted,** and the key comes from a license server. *Measure:* a
   license call before the first frame.

## Non-functional demands

| Quality | A media product demands | Where the run measures it |
|---|---|---|
| Speed | quick first frame; browsing pages not weighed down by media | `vitals`, `timeline.md` "Bytes" by type, the play step's requests |
| Crawlability | title pages crawlable with structured data; the stream itself is not | `seo` `content`, `structured-data`, `discovery` |
| Accessibility | captions, keyboard-operable controls with names, no sound that starts alone | `audit`, `keyboard`, `structure` |
| Languages | audio and subtitle tracks per language | `lang`, `hreflang-set`; manifest tracks (open point) |
| Offline and return visits | resume position; downloads in some apps | `storage` keys, a position write in a step, `service-worker` |
| Security | signed, expiring media addresses; DRM where licensed | `endpoint` query names, `cors`, `content-security-policy` `media-src` |
| Freshness | live streams refresh their playlist; catalogues change daily | `polling`, `cache-policy` |

## Decisions

Beside the six every report weighs (rendering, single-page or multi-page, data fetching, state,
styling, hosting), a media product decides these.

### How is the media delivered?

| Option | The capture shows | Look in |
|---|---|---|
| Adaptive streaming (HLS or DASH) | `.m3u8` or `.mpd`, then many segment requests | [Adaptive streaming](#adaptive-streaming) |
| One progressive file | one `.mp4`, `.webm`, `.mp3` address with range requests (`206`) | `inspect timeline` media rows |
| A hosted embed | an iframe to a video service | features, `third-party` |

> [!NOTE]
> **Textbook default: adaptive streaming from a CDN, segments of a few seconds in several
> bitrates.** State it first, then "In reality, <host> …".

### Which player, what protection, what loads before play?

Options and markers: [The player](#the-player), [DRM](#drm) and [Preloading](#preloading).

> [!NOTE]
> **Textbook default: an established library over Media Source Extensions, native playback where
> the browser has it; DRM for licensed catalogues, signed addresses for the rest; before play,
> only a poster and metadata.**

## Architecture, data model and interface

Expect these parts ([report.md](../report.md), parts 5 to 7). A part the run lacks is a finding:
say what was looked for.

```mermaid
flowchart LR
  subgraph server["Server and edge"]
    api["Catalogue and playback API"]
    cdn["Media CDN"]
    lic["License server"]
  end
  subgraph client["Client"]
    browse["Browse page"]
    watch["Watch page"]
    player["Player"]
    buf["Buffer (MediaSource)"]
    cdm["Decryption module"]
    beacon["Playback telemetry"]
  end
  api --> browse
  browse --> watch
  watch --> player
  cdn --> player
  player --> buf
  lic -.-> cdm
  cdm -.-> buf
  player --> beacon
```

| Entity | Source | Fields to look for | Held in |
|---|---|---|---|
| Title or track | server | id, title, duration, poster, availability | page payload, client cache |
| Playback session | server | manifest address, license address, expiry, resume position | memory |
| Rendition and tracks | manifest | resolution, bitrate, codecs, language | the player |
| Progress | client, server | position, updated at | storage, a write call |

The interface: catalogue calls, a playback call returning addresses, manifest and segments from a
media host, perhaps a license call, a progress write and quality telemetry.

## Deep dives

Ranked for media. The focus goes first ([README.md](README.md)); a dive with no evidence drops.

| Rank | Dive | Recipe | Why it ranks |
|---|---|---|---|
| 1 | Adaptive streaming | [below](#adaptive-streaming) | the defining constraint: steady playback |
| 2 | The player | [below](#the-player) | who fetches, buffers and switches |
| 3 | Preloading | [below](#preloading) | the time to the first frame |
| 4 | DRM | [below](#drm) | shapes the player and the start; drops without signals |
| 5 | Thumbnails and previews | [below](#thumbnails-and-previews) | browsing and seeking |
| 6 | Rendering | [rendering.md](../rendering.md) | the catalogue and title pages |
| 7 | Caching | [caching.md](../caching.md) | long-lived segments, short-lived manifests |
| 8 | Accessibility | [accessibility.md](../accessibility.md) | captions and player controls |

A play journey is usually needed: `web-teardown journey "play a title"`, `step begin "press
play"`, `web-teardown ab click <ref>`, `web-teardown ab wait 15000`, `step end`, then a seek step
(the owner signs in or pays: `step begin --by owner`). The automated browser may lack a codec or
decryption module: look for a player error.

### Adaptive streaming

**Look in:** the `manifest` marker; `media-manifest` items (the ladder, codecs, segment length,
encryption, live or on demand); `inspect timeline <page>` and `inspect timeline <step>` (media rows, `.m3u8`, `.mpd`, `.ts`,
`.m4s`, statuses, sizes); `step` items of the play journey (`api` labels, `requests`);
`endpoint` and `polling` items (segments fetched by script show as calls; a live playlist reload
may show as a poll); `inspect why <url>`; `inspect code <script> --find m3u8`, `--find mpd`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| HLS | `.m3u8`, `application/vnd.apple.mpegurl` or `application/x-mpegurl`; a multivariant playlist, then a media playlist, then `.ts` or `.m4s` segments |
| DASH | `.mpd`, `application/dash+xml`; one manifest, an init segment, then media segments |
| Byte ranges of one file per rendition | repeated requests to one address with a `Range` header, `206` answers |
| Progressive file | one media address, no manifest, bytes in a few large ranges |

A bitrate switch shows as segments moving to another rendition's path partway through. A live
stream asks for its playlist again at the segment pace.

**What it means:** shorter segments adapt sooner and cost more requests.

**When the run cannot show it:** bitrates, segment addresses and a license exchange are not in
the `media-manifest` items; a manifest whose body the recording did not keep says so; a run with
no play step has only what loads fetched. Infer from addresses, counts and code, marked inferred.

### The player

**Look in:** the `player` and `video-technology` markers; `inspect anatomy <page>` (player classes,
custom elements); `scripts.md` (the chunk that holds the player, loaded at once or on demand);
`inspect code` with `--find MediaSource`, `--find ManagedMediaSource`, `--find canPlayType`,
`--find Hls.isSupported`, `--find shaka`, `--find videojs`; `step` `triggers` for segment calls.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Native `<video>` | `src` or `<source>` to a file (or to `.m3u8` where the browser plays HLS: `canPlayType('application/vnd.apple.mpegurl')`); browser controls |
| hls.js | `Hls.isSupported`, event names such as `hlsManifestParsed` in code |
| Shaka or dash.js | `shaka.Player`, `shaka-` classes; `dashjs` in code |
| Video.js | `video-js`, `vjs-` classes |
| The company's own | `MediaSource`, `addSourceBuffer`, `appendBuffer` with no library name; a `blob:` source on the element |

**Media Source Extensions** (MSE) let script feed the media element; a `blob:` source is its sign.

**What it means:** script bytes before play, and who owns adaptation and controls.

**When the run cannot show it:** `inspect code` reads only first-load scripts, so a chunk loaded
by play is out of reach; the analyzer records no media element attributes or `blob:` sources.

### DRM

**Look in:** `inspect code --find requestMediaKeySystemAccess`, `--find com.widevine.alpha`,
`--find com.apple.fps`, `--find com.microsoft.playready`, `--find setMediaKeys`; calls in the play
step whose path says `license`, `widevine`, `fairplay`, `playready`, `certificate` or `drm`;
`endpoint` credential header names on them.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Widevine (Chrome, Firefox, Android) | `com.widevine.alpha`; a `POST` license call |
| FairPlay (Safari) | `com.apple.fps`, older `webkitneedkey`; a certificate fetch, then a license call |
| PlayReady (Edge, many TVs) | `com.microsoft.playready` |
| Clear Key or HLS AES-128 (key fetched openly) | `org.w3.clearkey`, or a key address named in an HLS playlist |
| None | segments play with no key system asked for and no license call |

**Encrypted Media Extensions** (EME) is the browser API between the player and the decryption
module.

**What it means:** an extra request before the first frame and per-browser paths.

**When the run cannot show it:** the analyzer records no EME calls. Key system names show support,
not use; a license call shows it running (name its path, never its body). Never try to get around
protection.

### Preloading

**Look in:** `inspect timeline <page>` (media and manifest requests before any click, their start,
priority, trigger); `document.md` loading table (`preload`, `preconnect` to the media host);
`timeline.md` "Bytes"; the play step's requests against the first load's; `inspect code --find
preload`, `--find autoplay`, `--find IntersectionObserver`, `--find pointerenter`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Nothing until play | poster image only; manifest and segments appear in the play step |
| Metadata (`preload="metadata"`) | a small range of the file, or the manifest alone, on load |
| Full (`preload="auto"`) or autoplay | segments on the first load without a click |
| On intent | media requests during a hover or scroll step |
| Player code on demand | the player chunk arrives only with the play step (a poster "facade") |

**What it means:** a faster first frame against bytes spent on visitors who never press play.

**When the run cannot show it:** the analyzer records no `preload`, `autoplay` or `poster`
attributes and no first-frame time; infer from request timing.

### Thumbnails and previews

**Look in:** image requests in `inspect timeline` and the step items (few large images while
seeking or hovering); `.vtt` requests; `inspect code --find thumbnails`, `--find xywh`, `--find
background-position`; image-service parameters on posters.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Sprite sheet with a WebVTT track | a `.vtt` whose cues point into one image (`#xywh=`); `background-position` moves over it |
| DASH or HLS image tracks | thumbnail or image-stream entries requested by the player |
| Posters only | no requests while seeking |

**What it means:** bytes per seek or hover against preview precision.

**When the run cannot show it:** without a seek or hover step it is unseen; the analyzer records
no `track` elements and no `.vtt` contents.

## Where makers publish

- **Engineering blogs:** Netflix TechBlog, YouTube's engineering blog, Vimeo, Twitch, Spotify
  Engineering, Mux's blog, the company's own.
- **Player and format makers:** hls.js, Shaka Player, dash.js and Video.js repositories and docs;
  Apple's HLS authoring guidance; the DASH Industry Forum.
- **Talks:** the Demuxed video-engineering conference.
- **Search:** `"<company>" video player engineering`, `"<company>" adaptive bitrate`, `"<company>"
  HLS OR DASH migration`, `"<company>" demuxed talk`. Public names only.
