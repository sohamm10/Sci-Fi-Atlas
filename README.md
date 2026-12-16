# Sci-Fi Atlas

Explore, rank and compare 1,100 science fiction films in ten subgenres.

**Live site: https://sohamm10.github.io/Sci-Fi-Atlas/**

![Home page in the Event Horizon theme](docs/screenshots/home.jpg)

![Rankings page in the Event Horizon theme](docs/screenshots/rankings.jpg)

| Browse, Neo-Kyoto | Film page, Arrakis |
|---|---|
| ![Browse page](docs/screenshots/browse.jpg) | ![Film page](docs/screenshots/movie.jpg) |
| **Compare, Orbital White** | **Browse, Phosphor** |
| ![Compare page](docs/screenshots/compare.jpg) | ![Browse page in green](docs/screenshots/phosphor.jpg) |

## What it does

- Ranks every film from 1 to 1,100 on its own Rankings page, by TMDB rating or by a score that also counts votes.
- Sorts films into ten subgenres. About a quarter fit none of them, such as most superhero films.
- Searches titles, directors and cast as you type, with filters you can share as a link.
- Compares two to four films side by side.
- Keeps your favorites together on one page: tap the bookmark on any film to add it.
- Saves your favorites, ratings and notes in your browser. Nothing is sent anywhere.
- Has five themes. Add `?theme=event-horizon`, `neo-kyoto`, `orbital-white`, `arrakis` or `phosphor` to the address to open one directly.
- Lets you change the fonts in **Settings**: 20 typefaces used in, or modelled on, commercial printing, for headings, text or both.

The subgenre introductions and "Claude's take" are opinions written by AI, and are labelled that way.

## Run it on your computer

You need Python 3.12 or later. There is nothing to install or build.

```
python -m http.server 8000 --bind 127.0.0.1
```

Then open http://127.0.0.1:8000. If the page stays on "Loading", refresh it: Python's small server sometimes drops files when many are requested at once.

## Refresh the film data

TMDB doesn't allow its data to be kept for more than six months. The current data was fetched on 16 December 2026 and must be refreshed or removed by 14 June 2027.

1. Get a free TMDB API key and put it in a file called `.env` in this folder: `TMDB_API_KEY=your_key`. Git ignores this file.
2. Run these in order:

```
python scripts/fetch_tmdb.py --refresh
python scripts/build_movies.py
python scripts/validate_data.py
python scripts/compare_ratings.py
```

The screenshots above also show TMDB images, so replace them at the same time.

To run the tests: `python -m unittest discover -s tests`

## How films are ranked and sorted

Score = (votes × rating + 1,000 × average rating) ÷ (votes + 1,000). Films with few votes are pulled towards the average.

The Atlas starts with the top 50 films in each subgenre by this score, then adds the 725 next best by TMDB rating. A film needs at least 500 TMDB votes, except that the top 50 in Cyberpunk and in Kaiju & Monsters go down to 100. To change the number added, use `python scripts/build_movies.py --extra 500`.

Subgenres come from the keyword rules in `scripts/subgenre_rules.json`, with corrections and reasons in `scripts/subgenre_overrides.json`.

## Who built it

Five AI agents: Claude, Antigravity, Codex, DeepSeek and Ollama. See the [agent report](reports/AGENT-REPORT.md) and the [build spec](docs/SPEC.md).

## Credits

- Film data and images: [TMDB](https://www.themoviedb.org). This website uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB.
- Fonts, all under the SIL Open Font License: Bodoni Moda, Hanken Grotesk, Sofia Sans Condensed, Sofia Sans Extra Condensed, Onest, DM Mono, Archivo, JetBrains Mono and the 20 print fonts in Settings. The licences are in `assets/fonts` and `assets/fonts/print`.

A personal, non-commercial demo.
