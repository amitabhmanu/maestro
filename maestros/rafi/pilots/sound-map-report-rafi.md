# Audio-only map of Rafi's songs: pilot report

Built and judged from the audio alone: no title, film, composer, year or popularity is used.
497 recordings. Neighbours = the 10 closest recordings by cosine similarity in the full vector space.

## Do the models hear the same thing?

Share of neighbours two views have in common (chance 0.02):

- clap and clap-lp4k: 0.56

Agreement of the audio clusters (adjusted Rand, 0 = chance, 1 = identical):

- clap and clap-lp4k: 0.55

## Each view

| view | clusters | silhouette | stability | 2D trust | same-upload neighbours | chance | near-duplicates |
|---|---|---|---|---|---|---|---|
| clap | 3 | 0.32 | 0.88 | 0.94 | 0.10 | 0.04 | 1 |
| clap-lp4k | 3 | 0.30 | 0.83 | 0.91 | 0.07 | 0.04 | 2 |

Stability: adjusted Rand between the clusters and clusters re-fitted on 80% samples. 2D trust: how well the map keeps each recording's true neighbours (1 = perfectly). Same-upload neighbours: share of neighbours from the same Internet Archive upload; far above chance means the model hears the transfer (noise, speed, EQ) rather than the music.

Listening test: 30 blind trials in the page (which of A and B sounds more like the anchor?).

## Your tagged gems (105 of 497 recordings)

| view | gem neighbours of gems | chance | gems more isolated (AUC, 0.5 = chance) |
|---|---|---|---|
| clap | 0.22 | 0.21 | 0.50 |
| clap-lp4k | 0.22 | 0.21 | 0.47 |
