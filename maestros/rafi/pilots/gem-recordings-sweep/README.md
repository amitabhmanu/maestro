# Gem recordings: sweep of collections the title search misses (4 Dec 2026)

`gem_recordings.py sweep` read every file of VintageSense (263 items), the Society of Indian Record
Collectors' uploads (MudritSangeet, 1,693 items) and Great 78 India (130 items) and matched them to the
gems published by 1965. Metadata only; matches were fetched to a temporary file, measured and deleted.

- 37 gems gained a recording (Rafi 30, Lata 7), all from VintageSense (`found_by`); a pick that was
  already good was never replaced (`replaced` says what the gem had).
- VintageSense files are about 26 kbps with ~3.9 kHz bandwidth. Added to the sound maps they clustered
  by that thin sound (Rafi: 55% of their neighbours were other VintageSense files, 13% by chance), so
  the published maps leave them out until every recording can be compared on the same bandwidth.
- Great 78 India sides are titled "None legible" (credits only), so none matched a title.
