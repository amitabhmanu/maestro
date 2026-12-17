# Celia Cruz: profiler dossier

*Profiled 17 Dec 2026 (subagent, no questions asked). Pack version 1 (draft).*

## Identity

| Field | Value | Source |
| --- | --- | --- |
| Wikidata | Q474045 (Cuban singer, 1925-2003) | https://query.wikidata.org/sparql |
| MusicBrainz | 7b8e1188-9ca4-4aa5-8393-172de6fa04de (area Cuba; 1,383 recordings, 231 release groups) | https://musicbrainz.org/artist/7b8e1188-9ca4-4aa5-8393-172de6fa04de |
| Discogs | 99729 (Wikidata P1953); MusicBrainz also links 3460149, unchecked | https://musicbrainz.org/artist/7b8e1188-9ca4-4aa5-8393-172de6fa04de |
| VIAF / ISNI / BnF / LC | 7573593 / 0000000115592780 / 138928653 / n88023201 | Wikidata; MusicBrainz url relations |
| Other | AllMusic mn0000186312, Last.fm "Celia+Cruz", Apple 105181, Deezer 5024 | Wikidata |
| Born / died | 21 Oct 1925 Havana (Wikidata also holds 1924) / 16 Jul 2003 Fort Lee, New Jersey | https://en.wikipedia.org/wiki/Celia_Cruz |
| Name variants | Úrsula Hilaria Celia de la Caridad Cruz Alfonso (baptismal); Celia Caridad Cruz Alfonso (birth certificate); Celia Cruz Knight (legal name to 1991); La Guarachera de Cuba; Queen of Salsa; MusicBrainz aliases Calia/Cella/Cellia Cruz, Celia Cruz & Friends, Celia Cruz Con Orquesta | Wikipedia; MusicBrainz |

Namesakes ruled out (maestro-identify): Q59599878 (another Célia Cruz item), Q92536268 (Célia Cruz, researcher).

## Career and roles

Singer only (acting in films and telenovelas is out of scope).

- 1947-50 Havana cabarets; 1948 first recordings in Venezuela with Las Mulatas de Fuego; santería recordings with Obdulio Morales' Coro Yoruba, released by Panart.
- 1950-65 lead singer of La Sonora Matancera, Seeco Records: debut 3 Aug 1950, first session 15 Dec 1950 ("Cao cao maní picao"); 188 songs with the band; gold record for "Burundanga" (1957). Left Havana 15 Jul 1960 for Mexico; to the US 1961; New York from 1962.
- 1966-73 Tico Records: five albums with Tito Puente (Son con guaguancó, 1966, with "Bemba colorá"), others with Memo Salamanca, Juan Bruno Tarraza, Lino Frías.
- 1973-92 Fania/Vaya: "Gracia divina" on Larry Harlow's Hommy (1973); Fania All-Stars live (San Juan 1973, Kinshasa 1974); Celia & Johnny (1974, "Quimbara"); albums with Willie Colón (1977, 1981, 1987), Sonora Ponceña (1979), Feliz Encuentro with Sonora Matancera (1982); Ritmo en el corazón with Ray Barretto (Grammy 1990).
- 1993-2003 RMM and Sony: Mi vida es cantar (1998, "La vida es un carnaval"), Siempre viviré (2000), La negra tiene tumbao (2001), Regalo del Alma (recorded Feb-Mar 2003, released after her death).

Source: https://en.wikipedia.org/wiki/Celia_Cruz; Matancera dates also https://en.wikipedia.org/wiki/La_Sonora_Matancera.

## Output structure

Unit: song; versions: work, recording, release. She re-recorded her signature songs across labels and decades and sang them live with the Fania All-Stars, and her Seeco sides fill dozens of compilations, so the song is the unit. Container: album, with each 1950-57 Seeco single treated as a small album (open question). No public session discography after 1960.

Recording places: the Seeco Matancera sessions 1950-60 were in Havana (Díaz Ayala's discography holds dates and matrices, but its FIU pages are unreachable from here); 1960-61 in Mexico City, from 1962 New York (band moved there). Tico, Fania, RMM and Sony recordings are New York based, but no reachable source gives per-session places. MusicBrainz rarely holds "recorded at" relations (not sampled). Atlas ids: `havana` (Q1563), `new-york` (Q60) in `maestros/atlas/lexicon/places.tsv`; the catalogue entry (Q474045) has no `city` yet.

## Published counts (checksum candidates)

| Scope | Count | Source |
| --- | --- | --- |
| Songs recorded with La Sonora Matancera, 1950-65 | 188 | https://en.wikipedia.org/wiki/Celia_Cruz |
| Studio albums | 37 | https://en.wikipedia.org/wiki/Celia_Cruz |
| Albums listed 1958-2019 (incl. compilations, live) | ~70 | https://en.wikipedia.org/wiki/Celia_Cruz (Discography section) |
| Grammy + Latin Grammy competitive nominations / wins | 21 / 6 (2 Grammy, 4 Latin Grammy) | https://en.wikipedia.org/wiki/Celia_Cruz |
| Records sold | over 30 million | https://en.wikipedia.org/wiki/Celia_Cruz |
| MusicBrainz recordings / release groups | 1,383 / 231 | https://musicbrainz.org/ws/2/recording?artist=7b8e1188-9ca4-4aa5-8393-172de6fa04de&limit=1&fmt=json |
| Wikipedia song articles | 15 | https://en.wikipedia.org/wiki/Category:Celia_Cruz_songs |

## Collaborators

| Role | Most frequent |
| --- | --- |
| Bands | La Sonora Matancera, Tito Puente's orchestra, Fania All-Stars, Sonora Ponceña |
| Partners on albums | Johnny Pacheco, Willie Colón, Tito Puente, Ray Barretto, Pete "El Conde" Rodríguez |
| Directors / arrangers | Rogelio Martínez, Pedro Knight (husband, manager, director from 1965), Memo Salamanca, Juan Bruno Tarraza, Lino Frías |
| Co-singers at Matancera | Celio González, Willy "El Baby" Rodríguez |

## Attribution risks

- Compilations: Seeco, Palladium, Orfeón and later labels reissued the Matancera sides endlessly; their release dates must not date songs (`reissues_after: 2004`, Discogs as enrich only).
- Re-recordings and live versions of the same song ("Bemba colorá" on Tico 1966, Fania All-Stars live 1973 onward, SummerStage 2002).
- Matancera credits: many Seeco releases credit "La Sonora Matancera" alone; songs sung by Celio González or others on shared albums must not be given to her (verification: credit).
- Covers she recorded of others' hits (I Will Survive, Oye Cómo Va, Guantanamera) appear in Wikipedia's category of her songs.
- 1999 "En Vivo" CMQ and Radio Progreso releases are archive radio tapes from the 1950s, released decades later.

## Sources

| Source | Coverage | Authority | Lineage | Access | Structure | Publishable |
| --- | --- | --- | --- | --- | --- | --- |
| MusicBrainz | releases and recordings, all years | careful aggregator | musicbrainz | api (1 req/s) | structured | yes (CC0) |
| Discogs 99729 | releases, catalogue numbers | aggregator | discogs | api; needs DISCOGS_TOKEN (unauthenticated calls refused 17 Dec 2026) | structured | facts yes |
| Díaz Ayala, Encyclopedic Discography of Cuban Music 1925-1960 (FIU) | Havana sessions 1950-60 with dates | primary-grade register | diaz_ayala | unavailable here (latinpop.fiu.edu no answer) | semi | facts yes |
| sonoramatancera.com | Matancera artists' recordings | fan register | sonoramatancera | unavailable (sandbox blocks host; robots.txt unreadable) | semi | facts yes |
| Wikipedia (en) | album list, awards, song articles | secondary | wiki | crawlable | semi | yes |
| Wikidata | ids, awards | secondary | wiki | api | structured | yes |
| Last.fm, YouTube | modern listening | signal | own | api with keys | structured | counts only |

es.wikipedia has no separate discography page (WebFetch of https://es.wikipedia.org/wiki/Celia_Cruz, 17 Dec 2026); English Wikipedia's "Celia Cruz discography" does not exist.

## Registers

- Tier A 1950-60 (Havana Seeco): Díaz Ayala's discography is the register; blocked here, so the user would save its pages and an extractor is needed. Checksum 188 Matancera songs (1950-65) from Wikipedia.
- Tier A 1960-2003: no track-level register; estimated from MusicBrainz and Discogs (two lineages) plus the Wikipedia album list (37 studio albums).
- Tier B: no register; MusicBrainz live releases and Fania All-Stars albums.

## Popularity signals

| Dimension | Signals available |
| --- | --- |
| Contemporary | Billboard Tropical/Latin charts (no source page found yet), Grammy and Latin Grammy (21 nominations, 6 wins), Premio Lo Nuestro (4 awards 2003, posthumous 2004), gold record "Burundanga" 1957 |
| Enduring | 15 Wikipedia song articles, Last.fm, YouTube label channels, reissue counts |
| Esteem | Billboard Latin Music Hall of Fame 1994, National Medal of Arts 1994, Grammy Lifetime Achievement 2016 |

No expert gem lists found (`expert_lists.tsv` is empty).

## Open questions

See the pack's `open_questions` (home place split Havana/New York, session places, Seeco singles as containers, live/radio tier, guest appearances, pre-Matancera recordings, Discogs token and second id, Billboard chart source).
