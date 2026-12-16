# Sci-Fi Atlas: build spec

Static site on GitHub Pages under `/Sci-Fi-Atlas/`. Plain HTML, CSS and ES modules. No framework, no build step, no CDN.
All paths are relative with exact capitals. One page (`index.html`) with hash routes. The site never calls the TMDB API; it only loads images from TMDB's image host.

## 1. File ownership

| Files | Owner |
|---|---|
| `scripts/*.py`, `tests/*.py` | DeepSeek |
| `scripts/subgenre_rules.json` | Ollama draft, Claude review |
| `index.html`, `css/**`, `assets/img/**` (except `tmdb-logo.svg`) | Antigravity |
| `js/**` | Codex |
| `data/**`, `docs/**`, `reports/**`, `README.md`, `.gitignore`, git | Claude |
| `assets/fonts/**`, `assets/img/tmdb-logo.svg` | Claude (already present, do not change) |

Never open, search or print `.env`. Never touch git. Never read `.cache/`.

## 2. Data

`data/movies.json`

```
{ schema: 1, fetchedAt: ISO UTC, refreshBy: "YYYY-MM-DD", source: "TMDB",
  imageBase: "https://image.tmdb.org/t/p/",          // URL = imageBase + size + path
  ranking: { m: number, c: number, formula: string },
  subgenres: [ { id, name, count, minVotes: 500|100, movieIds: [best first] } ],
  movies: [ { id, title, originalTitle, year, releaseDate, runtime (minutes), rating (TMDB, 0-10, 1 decimal),
              votes, weighted (3 decimals), overallRank, overview, tagline,
              directors: [string], cast: [ { name, character } ] (max 8),
              poster: "/x.jpg"|null, backdrop: "/x.jpg"|null, imdbId: "tt..."|null,
              subgenres: [id], ranks: { subgenreId: rank } } ] }
```

- `subgenres` and `ranks` hold exactly the subgenre lists (top 50) the movie appears in. Both always have at least one entry.
- Image sizes used: posters `w185`, `w342`, `w500` (2:3); backdrops `w780`, `w1280` (16:9).
- Subgenre ids, in order: `space-opera`, `cyberpunk`, `time-travel`, `dystopian`, `post-apocalyptic`, `alien-contact`, `ai-robots`, `sci-fi-horror`, `kaiju-monsters`, `sci-fi-comedy`.

`data/editorial.json`: `{ subgenres: { id: { intro } }, takes: { "<movie id>": "text" } }`

`data/agent-report.json`: `{ generatedAt, elapsed, waiting, intro, agents: [row], total: row, notes: [string] }`, where
`row = { name, model, built, tasks: "done / failed / retried", time, tokensIn, tokensOut, cost, extraCost, contribution: number }`
and time, tokensIn, tokensOut, cost and extraCost are `{ value: string|number, basis: "measured"|"estimated"|"not available" }`.

The files in `data/` are invented samples during development. `sample/` holds sample images.

## 3. Routes

- `#/` home
- `#/browse?sub=a,b&decade=1980&min=7&rmin=90&rmax=150&q=text&watch=1&sort=weighted&dir=desc&view=grid|table`
- `#/movie/<id>`
- `#/compare?ids=1,2,3`
- `#/making-of`

`?theme=<id>` in the query string (before the hash) selects and saves a theme. Unknown route or id shows the `not-found` view.

Sort keys: `weighted` (default, desc), `rating`, `votes`, `year`, `runtime`, `title` (default asc), `mine`. Movies with no personal rating always come last for `mine`, in both directions.
With exactly one subgenre selected, show that subgenre's intro and each movie's rank in it; otherwise show overall rank.

## 4. HTML and JavaScript contract

Antigravity writes the markup; Codex only fills it. JS finds elements by `id` and `data-*`, never by class. CSS styles by class and by the state hooks below.
JS may add only these state hooks: `hidden`, `aria-*`, `.is-loaded` on images, `.is-best` on compare cells, `data-*` listed here, and the CSS custom properties `--value` (0-1) and `--i` (index).

Head: `js/theme-boot.js` is a small classic, blocking script placed before the stylesheets. `js/main.js` is `type="module"`.

`<html data-theme="event-horizon" data-route="home">`: JS keeps both current.

Views, each a `<section data-view="NAME" hidden>` in `<main id="main" tabindex="-1">`: `home`, `browse`, `movie`, `compare`, `making-of`, `not-found`. Each has one `<h1 tabindex="-1">`, which receives focus after navigation. Also `<div id="loading">`, `<div id="load-error" hidden>` with `<button data-action="retry">`, and `<div id="announcer" class="visually-hidden" aria-live="polite">`.

Header: skip link to `#main`, wordmark link to `#/`, nav links with `data-nav="browse|compare|making-of"` (JS sets `aria-current="page"`), and `<button data-action="open-themes">`.

Theme picker: `<dialog id="theme-dialog">` with five `<button data-set-theme="ID" aria-pressed>`; each holds a small live preview element with its own `data-theme="ID"`. Close with `<button data-action="close-dialog">`.

### Slots
`data-slot="name"` gets text. `data-slot-img="poster|backdrop"` is an `<img>`; JS sets `src`, `srcset`, `sizes` (from `data-sizes`), `alt`. Its parent has `data-frame`. When the image is missing or fails, JS sets `data-empty` on that frame, hides the img, and the frame shows its `data-slot="fallbackTitle"` in a designed fallback. `data-href="movie|tmdb|imdb"` is a link whose `href` JS sets; it is hidden when there is no target. `data-list="name"` is a container that JS fills.

### Templates (`<template id>` before the module script)
- `tpl-card`: `<article data-movie>`: poster frame, link `data-href="movie"` around the title, slots `title year rank rating votes runtime`, buttons `data-action="toggle-compare"` and `data-action="toggle-watch"` (`aria-pressed`), and `data-slot="mine"` (hidden when there is no personal rating).
- `tpl-row`: `<tr data-movie>` for the table: slots `rank title year rating votes runtime director mine`, same two buttons.
- `tpl-tile`: subgenre tile link `data-href="subgenre"` with a backdrop frame, slots `name count`; JS sets `data-sub="ID"`.
- `tpl-top`: top 10 list item: slots `rank title year rating votes director`, poster frame, `data-href="movie"`.
- `tpl-chip`: `<a>` subgenre chip with slots `name rank`; JS sets `data-sub` and `href`.
- `tpl-cast`: `<li>` with slots `name character`.
- `tpl-sub-option`: filter `<label data-sub>` with a checkbox and slot `name`.
- `tpl-compare-head`: `<th scope="col">` with poster frame, `data-href="movie"`, slots `title year`, `<button data-action="remove-compare">`.
- `tpl-bar`: rating chart row: slots `title rating`, bar element using `--value`.
- `tpl-agent`: `<tr>` with slots `name model built tasks time tokensIn tokensOut cost extraCost contribution`; JS sets `data-basis` on the five measured/estimated cells and appends a visible text label.

### Views
- **home**: hero `data-hero`: backdrop frame, slots `title tagline year runtime director rating votes`, `data-href="movie"`; `data-list="tiles"`; `<ol data-list="top10">`; slots `movieCount fetchedAt`.
- **browse**: `<form id="filters">` with `input[type=search][name=q]`, `data-list="subOptions"`, `select[name=decade]`, `input[type=range][name=min]` (0 to 9, step 0.5, with `<output data-slot="minOut">`), `input[type=number][name=rmin]`, `[name=rmax]`, `input[type=checkbox][name=watch]`, `select[name=sort]` (options by sort key), `<button data-action="toggle-dir">` with `data-dir`, `<button data-action="set-view" data-value="grid|table" aria-pressed>`, `<button type="button" data-action="clear-filters">`. On phones the filters sit in `<details id="filter-panel">`. Then `data-slot="resultCount"`, `data-block="subIntro"` (slots `subName subIntro`, AI label), `data-list="grid"`, a table wrapper `data-block="table"` with `<tbody data-list="rows">`, `data-block="empty"`, and `<button data-action="show-more">`. Table headers for sortable columns hold `<button data-sort-key>`; JS sets `aria-sort` on the `<th>`.
- **movie**: backdrop and poster frames, slots `title originalTitle tagline year runtime director rating votes weighted overallRank overview`, `data-list="chips"`, `data-list="cast"`, links `tmdb` and `imdb`, `data-block="take"` with slot `take` and the visible label "Claude's take: AI-written opinion", both action buttons, and `<form id="my-notes">` with `input[type=range][name=mine]` (1 to 10, step 0.5), `<output data-slot="mineOut">`, `textarea[name=note]` (max 1000), `<button data-action="clear-mine">` and `data-slot="saveStatus"`.
- **compare**: `data-block="compareEmpty"`, `data-block="compareTable"` with `<tr data-list="heads">` and one `<tr data-row="KEY">` per row (`rating votes weighted year runtime director subgenres mine`, each starting with `<th scope="row">`), `data-list="bars"`, and an add-movie search `input[type=search][name=add]` with `data-list="suggestions"`. Best value (`.is-best` plus visually hidden "best") only for rating, votes, weighted and mine, and only when not all equal.
- **making-of**: slots `intro elapsed waiting generatedAt`, `<tbody data-list="agents">`, `<tfoot data-list="agentTotal">`, `data-list="contribution"` (uses `tpl-bar`), `data-list="notes"`, plus static prose about how the site was made.

Compare tray: `<aside id="compare-tray" hidden>` with slot `trayCount`, link `data-href="compare"`, `<button data-action="clear-compare">`.

Footer: TMDB logo linking to https://www.themoviedb.org, unmodified and smaller than our wordmark, and the exact text: "This website uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB." Then: "A personal, non-commercial demo.", slot `fetchedAt`, and a link to https://github.com/sohamm10/Sci-Fi-Atlas.

## 5. Saved data
`localStorage`: `sfa.theme` (id), `sfa.user` (`{ "<id>": { rating, note, watch } }`), `sfa.compare` (array of ids, max 4). All access is wrapped so that blocked or corrupt storage never breaks the site.

`sfa.fonts` (`{ head, text }`, ids from `js/fonts.js`): the fonts chosen in Settings. They override the theme's fonts through `data-font-head` and `data-font-text` on `<html>`. `css/print-fonts.css` and `js/fonts.js` hold the 20 choices.

## 6. Security and robustness
Text only through `textContent`. No `innerHTML` with data. Validate ids, route values, theme ids and saved data. External links use `rel="noopener"`.

## 7. Design direction
A premium film magazine: images lead, type is the second voice, chrome is quiet. Asymmetric editorial layouts, strong size contrast, real grid discipline. The TMDB rating is always labelled "TMDB rating".
Avoid: neon gradients, glow on everything, glassmorphism, rows of identical rounded cards with icons, emoji, filler text.

Tokens live on `[data-theme="ID"]` selectors, not only on `html`, so nested previews work. `css/base.css` (tokens, reset, type), `css/layout.css`, `css/components.css`, `css/themes/<id>.css` (fonts and overrides only). Tokens cover: colour, font family, width, weight, tracking and case, radius, corner clip, border, texture, image filter, spacing scale, duration and easing. Each `[data-sub]` sets `--accent-sub`, tuned per theme.

| Theme | Colours | Type | Shape, texture, image | Motion |
|---|---|---|---|---|
| `event-horizon` (default) | #07080B, #F2EEE6, #FFB454 | Bodoni Moda display, Hanken Grotesk text | Square, hairlines, full-bleed images | Slow fades, 600-900 ms |
| `neo-kyoto` | #0D0B14, #FF3B4E, #9BE8F0 | Sofia Sans Extra Condensed display, Sofia Sans Condensed text | Cut corners, dense panels, hard contrast | Snappy, 90-140 ms |
| `orbital-white` | #F4F6F8, #14181D, #FF5A1F | Onest, with DM Mono labels | Rounded modules, precise visible grid | Even, 200 ms |
| `arrakis` | #E9D8BC, #2B1B12, #C8501E | Archivo at width 125, heavy display | Large calm spaces, subtle grain, warm tint | Slow drift, 500 ms |
| `phosphor` | #060A07, #7CFFB2, #2F6B4A | JetBrains Mono | Fine rules, duotone images until hover or focus | Stepped or instant |

Dim phosphor green is for rules and decoration, not text. Text contrast is at least 4.5:1 (3:1 for large text and control edges); adjust colours where needed.
Fonts are in `assets/fonts/<name>-latin.woff2` and `-latin-ext.woff2` (variable, except DM Mono 400): `bodoni-moda`, `hanken-grotesk`, `sofia-sans-extra-condensed`, `sofia-sans-condensed`, `onest`, `dm-mono`, `archivo`, `jetbrains-mono`. Use `unicode-range` and `font-display: swap`. Theme previews must not trigger other themes' fonts.
Images are altered only with CSS at display time.

## 8. Quality bar
Works from 360 px to 1920 px with no sideways page scroll. Touch targets at least 44 px on phones. Visible focus everywhere. `prefers-reduced-motion` removes movement. Image boxes reserve their space. Below-the-fold images are lazy. No console errors.

## 9. Update: 1,100 films and the Rankings view

This section overrides earlier ones where they differ.

### Data
- The Atlas keeps every film in the ten top-50 lists and adds the next best films (725, for 1,100 in all): those with 500+ votes that are not already in, ordered by unrounded TMDB rating (then votes, then id).
- Each movie gains `ratingRank`: its position from 1 to the total number of films, by unrounded TMDB rating, then votes, then id. No gaps, never null.
- `overallRank` still orders every film by weighted score, 1 to the total.
- Subgenre lists: the first 50 places are chosen exactly as before. Added films that match a subgenre's rules follow from place 51, ordered by weighted score. `count`, `movieIds`, `ranks` and `subgenres` include them. `minVotes` still describes the top 50.
- An added film may match no subgenre: `subgenres: []` and `ranks: {}` are valid.
- New top-level field: `added: { count: number, minVotes: 500 }`.

### Route
`#/rankings?by=weighted&page=2&q=text`. Defaults are left out: `by=rating`, page 1, no search. 100 films a page. An out-of-range or invalid value falls back to the default.
`by=rating` uses `ratingRank`; `by=weighted` uses `overallRank`. Search filters the list but keeps each film's true rank.

### Contract
- Nav: `<a data-nav="rankings" href="#/rankings">Rankings</a>`, between Browse and Compare.
- `<section data-view="rankings" hidden>` with an `<h1 tabindex="-1">` and:
  - `data-slot="rankCount"` (for example "1,100 films") and `data-slot="rankNote"` (one sentence on how the order works).
  - Two buttons `data-action="rank-by" data-value="rating|weighted" aria-pressed`.
  - `<input type="search" id="rank-search" name="rankq">` with a label. It is outside `#filters`.
  - `<ol data-list="podium">`: the top three, only on page 1 without a search. Filled from `tpl-podium`: an `<li data-movie>` with a backdrop frame, slots `rank title year director rating votes`, `data-href="movie"`.
  - `<nav data-list="rankPages" aria-label="Ranking pages">`, used above the table, and a second one with `data-list="rankPagesEnd"` below it. Filled from `tpl-rank-page`: an `<a>` with slot `label` ("1–100"); JS sets `href` and `aria-current="page"`. Hidden while searching or when there is one page.
  - `data-block="rankTable"`: a table in its own scrolling wrapper, columns Rank, Film, Year, Director, Runtime, TMDB rating, Votes, Mine, Actions; `<tbody data-list="rankRows">`.
  - `tpl-rank-row`: `<tr data-movie>` with a small poster frame (`data-slot-img="poster"`, with `data-sizes`), `data-href="movie"` around slot `title`, slots `rank year director runtime rating votes mine`, a thin rating bar element `data-bar` that uses `--value` (rating / 10), and the two action buttons from `tpl-row`.
  - `data-block="rankEmpty"`: shown when a search finds nothing.
- The podium films also appear in the table, so the table is always complete.
- Movie view: `data-slot="ratingRank"`, for example "#12 of 1,100", beside the overall rank, labelled "By TMDB rating".
- Movie view: the chips area is hidden when a film has no subgenre.
- `sample/movies.json` is an invented sample of this schema.

### Search on phones and Favorites
- Up to 640 px wide, the header has its own search form (`#header-search`), which opens Browse with the search term. Browse and Rankings show their own search field instead. On Browse the field sits above the filter panel and belongs to the form through `form="filters"`.
- `#/favorites` shows every film marked with the bookmark button, best TMDB rating first. Favorites are the films with `watch: true` in `sfa.user`, so an older watchlist carries over. The header link shows the count, and `#toast` offers "View favorites" after adding and "Undo" after removing on that page.
