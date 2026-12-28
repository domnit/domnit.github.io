# Muni map source

Builds [`muni.html`](https://domnit.github.io/muni.html), a kid-friendly map of every San Francisco Muni line. The page is one self-contained file.

## Update to the latest schedule

    pip install -r requirements.txt
    python3 build.py
    python3 tests/lines.py
    python3 tests/taps.py      # needs playwright and Chrome

`build.py` downloads fresh data, rewrites `../muni.html` and prints which lines changed. Muni changes service every 3 to 6 months.

## Change the design

Edit `template.html`, never `muni.html`, then run `python3 build.py --cached`.

## Files

- `template.html`: page design and code, with placeholders for data, fonts and dates
- `build_data.py`: turns schedule and street data into packed map data
- `base.json`: land, parks and lakes, made by `base_map.py` (rarely needs rerunning)
- `data/`: downloads and working files, not committed

A new variant of a line, such as an Owl, goes under its parent in the carousel through `FAM` in `build_data.py`. Line names are in `NAME`.

## Sources

- Routes, stops and dates: SFMTA schedule feed (GTFS). The license notice it requires is in the page's info card. Its license doesn't allow Muni logos.
- Street names and parks: DataSF
- Shoreline and lakes: US Census TIGER/Line 2024
- Font: Lexend, SIL Open Font License (`fonts/LICENSE`)
