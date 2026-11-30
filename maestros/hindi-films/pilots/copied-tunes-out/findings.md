# Copied tunes pilot: findings (30 Nov 2026)

**Question (Amitabh, 29 Nov):** can song vectors show that one song copies another's tune
(e.g. "Jab koi baat bigad jaye", Jurm 1990, from "500 Miles")?

**Test.** 30 documented copy/source pairs (HuffPost, DESIblitz, Scoopwhoop, Medium lists) plus 54
decoys, 111 of 114 tracks analysed from 30-second iTunes previews (analysed and deleted; features
only). For each copy, all 110 other tracks are ranked; success = true source near the top.
Four representations: timbre (MFCC, a plain "sound" vector), 2DFTM chroma vector, chroma
alignment (Qmax, key and tempo invariant), melody alignment (pYIN).

## Result: on previews, no method works

| method | top 1 | top 5 | median rank | MRR (random 0.048) |
|---|---|---|---|---|
| timbre | 0 | 1 | 48 | 0.035 |
| 2DFTM vector | 0 | 1 | 38 | 0.054 |
| chroma alignment | 0 | 3 | 37 | 0.064 |
| melody alignment | 0 | 2 | 62 | 0.058 |
| chroma + melody | 1 | 4 | 41 | 0.096 |

27 queries. Jab koi baat → 500 Miles: 4th of 110 by chroma, 15th by chroma+melody, 87th by timbre.
Only Shikdum → Simarik came first.

## Why, and what this does and does not show

1. **The input was wrong, not (only) the method.** A 30-second preview is an arbitrary slice; the
   copy's slice and the source's slice usually cover different parts of the song (often the
   copied mukhda is in neither). Cover-song methods are built and measured on full tracks.
2. **iTunes matching picked wrong versions for ~10 of 27 pairs:** sad version (p01), remix (p03),
   BollyTech/dance/jhankar/lofi mixes (p11, p16, p21, p27), recreated version (p18), live (p26),
   wrong song (p02 source = "Island of Love"), unknown cover (p05). Even on the ~17 clean pairs the
   ranks stay poor, which points back to reason 1.
3. **The plain sound vector (timbre) is at chance, as expected:** a copy changes singer, language
   and arrangement. Any tune detector must use melody/harmony with key and tempo removed.
4. The synthetic check (same tune, other key, tempo and timbre) is solved perfectly by chroma and
   melody alignment, so the code does what it should; it was never given overlapping material.

So the pilot does not show that vectors can't find copies; it shows previews can't test it.

## What it needs

- **Full-length, lawfully obtained audio** for both songs of each pair: the user's own purchased
  or ripped copies (features only, per CLAUDE.md), or public-domain recordings (India: published
  1965 or earlier; available from archive.org on the PC).
- **Pinned versions** (`itunes_id` or a file path per row), never search-matched.
- **A trained cover-song model** instead of hand-built features: open models trained on
  Discogs-VI / SHS (e.g. ByteCover/CoverHunter-style, CLEWS) report MAP around 0.6 to 0.9 on full
  tracks; Qmax alignment is the classic baseline.
- Ground truth from text (itwofs.com, the lists above) is easy and can be stored now as sourced
  claims ("tune source"), independent of audio.

## Full tracks from archive.org (30 Nov, recordings published by 1965)

12 reported copies where both songs predate 1966, plus 28 decoys (`copied_tunes_pre1966.tsv`,
results in `copied-tunes-ia/`). archive.org search found 33 of 52 rows but only 2 of the 12 Hindi
copies (Babuji Dheere Chalna, Dil Deke Dekho), so only 2 pairs could be tested; neither source came
in the top 5 (Quizas ranked 9th by melody; Sugartime 18th to 30th). Several matches were other
artists' 78s, a "revival" or undated items; two out-of-scope matches (a modern accordion cover,
a remix) had their features deleted afterwards.

Conclusion: archive.org cannot supply the Hindi side of the known copies, so it cannot test the
method either. The test needs pinned recordings the user owns (`local` mode).
