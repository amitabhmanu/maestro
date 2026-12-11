# Clean recordings for every Rafi and Lata song up to 1965

`gem_recordings.py search` over the 5,259 Tier A songs released up to 1965 that are not gems, then `sweep` over the whole VintageSense, record collectors' society and Great 78 India collections. Metadata only: no audio is kept.

- `best.csv.gz`: one row per song: the recording picked (Internet Archive identifier and file), its measured quality, and `found_by` / `replaced` for sweep picks.
- `summary.json`: counts per singer.

| | songs | clean recording now | new to the maps | better than before |
|---|---|---|---|---|
| Rafi | 2,438 | 406 | 298 | 12 |
| Lata | 2,821 | 562 | 386 | 17 |

A sweep pick (mostly VintageSense, 26 kbps, about 3.9 kHz wide) fills gaps only: where the search already had a good recording, that one stays (3 sweep picks reverted).

The sound maps (`../sound-map.html`) now hold every one of these recordings, heard two ways: CLAP as is, and CLAP on the same recording cut to 3.8 kHz (`clap-lp4k`), so a narrow 78 transfer and a full-band one are heard through the same band. Reports: `../sound-map-report-rafi.md`, `../sound-map-report-lata.md`.
