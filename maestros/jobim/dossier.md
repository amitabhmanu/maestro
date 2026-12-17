# Antônio Carlos Jobim: profiler dossier

*Profiled 17 Dec 2026. Pack version 1 (draft).*

## Identity

| Field | Value | Source |
| --- | --- | --- |
| Wikidata | Q200131 | `maestro-identify` (one candidate); https://www.wikidata.org/wiki/Q200131 |
| MusicBrainz | 7a8dbe84-f4c0-4457-bfa3-edced1f8cde0 | https://musicbrainz.org/artist/7a8dbe84-f4c0-4457-bfa3-edced1f8cde0 |
| Discogs | 27991 | Wikidata P1953 (SPARQL, 17 Dec 2026) |
| VIAF / ISNI / BnF | 51875584 / 0000000122798998 / 13895655z | `maestro-identify` (Wikidata) |
| Born / died | 25 Jan 1927, Tijuca, Rio de Janeiro / 8 Dec 1994, New York | Wikidata; https://en.wikipedia.org/wiki/Ant%C3%B4nio_Carlos_Jobim |
| Home city | atlas place `rio` (Q8678), added as `city` on his catalogue entry | `maestros/atlas/lexicon/places.tsv` |
| Name variants | Tom Jobim, Antonio Carlos Jobim, Antônio Carlos Brasileiro de Almeida Jobim, A. C. Jobim, Antonio Jobim | Wikidata aliases |

Namesakes ruled out: no other Wikidata human matched. Family members credited separately: Paulo Jobim (son, co-writer on 4 MusicBrainz works) and Daniel Jobim (grandson, pianist).

## Career and roles

- Late 1940s to 1952: pianist in Rio bars and nightclubs; early 1950s arranger at Continental. First recorded composition April 1953, "Incerteza" (lyrics Newton Mendonça), sung by Mauricy Moura (en.wikipedia).
- 1956-1959: Orfeu da Conceição with Vinicius de Moraes (stage), Black Orpheus (film, 1959), Chega de Saudade and Desafinado on João Gilberto's records: bossa nova.
- 1960s: international standards (Getz/Gilberto 1964: Album of the Year; "The Girl from Ipanema" Record of the Year), Sinatra & Jobim (1967), Wave (1967).
- 1970s-1994: Stone Flower, Matita Perê, Elis & Tom (1974), Urubu, Terra Brasilis, Passarim (1987), Antonio Brasileiro (1994, Grammy Best Latin Jazz). Inédito (recorded 1987, issued 1995) and Minha Alma Canta (1997) are posthumous issues.

Roles (MusicBrainz works, his own credit, 304 works): composer only 144; composer and lyricist 34; writer 49 (alone or with composer); lyricist only 6; no writing credit 64 (other writers' songs he recorded or arranged); 1 dedication. So roughly composer ~95% of his works, words on ~15%. He was also singer, pianist, guitarist and arranger on his own albums: those recordings are versions of his works. Source: https://musicbrainz.org/ws/2/work?artist=7a8dbe84-f4c0-4457-bfa3-edced1f8cde0&limit=100&offset=0&fmt=json&inc=artist-rels (4 pages).

## Output structure

Unit: the work (song or instrumental piece). Recordings and releases are versions; foreign-lyric versions ("The Girl from Ipanema", "Les eaux de mars", Finnish, Estonian, Hebrew, Japanese versions in MusicBrainz) are the same work. No natural container: most songs premiered on other singers' records, so `container: none`; extended works (Orfeu da Conceição 1956, Sinfonia do Rio de Janeiro 1954 with Billy Blanco, Brasília - Sinfonia da Alvorada 1961) and film/TV scores are tier B units. MusicBrainz splits suites into movements ("Brasília, Sinfonia da Alvorada: II. O Homem"; "Orfeu negro: III. A felicidade"): resolution must keep movements as parts, and "A Felicidade" the song as its own work.

Film and TV scores on Wikidata (P86): Black Orpheus (1959), Porto das Caixas (1962), The Adventurers (1970), A Casa Assassinada (1971), Sagarana: The Duel (1973), Gabriela (1983), Páginas da Vida (TV), plus later uses (Comedian 2002, Easter Eggs 2020: reuse, not new scores). Discography soundtracks: Black Orpheus, The Adventurers, Gabriela, Moments of Play (1986). Sources: Wikidata SPARQL (17 Dec 2026); https://en.wikipedia.org/wiki/Ant%C3%B4nio_Carlos_Jobim_discography

## Published counts (checksum candidates)

| Scope | Count | Source |
| --- | --- | --- |
| Songs in his archive (estimate, "more than") | 400 | https://diariodorio.com/cultura/2026/11/20/pesquisador-encontra-12-musicas-ineditas-de-tom-jobim-guardadas-desde-1950-e-ja-tem-data-para-apresenta-las.html |
| Unpublished songs 1952-59 found in the archive (book Jan 2027) | 12 | same |
| MusicBrainz works linked to him (any relation) | 304 (~240 as writer) | MusicBrainz API, 17 Dec 2026 |
| Wikidata works with him as composer or lyricist | 52 | Wikidata SPARQL, 17 Dec 2026 |
| Jobim archive: score items / manuscripts / phonogram records / home recordings | 1,207 / 734 / 3,569 / 127 | https://www.jobim.org/jobim |
| Wikipedia discography "Songs" list | ~60 | https://en.wikipedia.org/wiki/Ant%C3%B4nio_Carlos_Jobim_discography |
| Re-recordings of "Garota de Ipanema" (ECAD) | ~240 | https://www4.ecad.org.br/?p=8785 |
| Grammy nominations (won Best Latin Jazz 1995; Lifetime Achievement 2012) | 5 | https://en.wikipedia.org/wiki/Ant%C3%B4nio_Carlos_Jobim |

## Collaborators

| Role | Most frequent (MusicBrainz co-credits on his works) |
| --- | --- |
| Lyricists | Vinicius de Moraes 97, Chico Buarque 20, Newton Mendonça 17, Gene Lees 11, Aloysio de Oliveira 9, Ray Gilbert 7, Dolores Duran 5, Norman Gimbel 5, Ronaldo Bastos 4 |
| Co-composers | Luiz Bonfá 10, Paulo Jobim 4, Baden Powell 4, Toquinho 4 |
| Arrangers | Claus Ogerman, Eumir Deodato, Nelson Riddle (en.wikipedia) |
| Performers | João Gilberto, Stan Getz, Astrud Gilberto, Frank Sinatra, Elis Regina, Elizeth Cardoso, Sylvia Telles, Miúcha |

## Attribution risks

- Co-writing: Newton Mendonça's share of "Desafinado" and "Samba de Uma Nota Só" has long been argued; Luiz Bonfá shares Black Orpheus credits (Manhã de Carnaval is Bonfá's, not Jobim's); some songs credit Jobim/Vinicius where the film used only part. Keep every credit as a claim with its source.
- English lyricists (Gimbel, Lees, Gilbert) appear as lyricists on separate MusicBrainz works for English versions; these must join the original work, not make new ones.
- MusicBrainz includes 64 works with no writing credit for Jobim (Ary Barroso, Caymmi, Gershwin, Irving Berlin songs he recorded or arranged): `musicbrainz_works` must not make them units.
- Movements of suites as separate works; the same title as song and movement ("A Felicidade").
- Wikidata P86 is set on songs as well as films; core `wikidata_films` would make ~37 songs film scores (pack open question 4).
- Posthumous publication (the 2027 inéditas) must be dated by composition (1952-59), not publication.

## Sources

| Source | Coverage | Authority | Lineage | Access | Structure | Publishable |
| --- | --- | --- | --- | --- | --- | --- |
| MusicBrainz works | ~240 works with credits, translations, movements | community database | musicbrainz | api (1 rps) | structured | yes (CC0) |
| Wikidata | 52 works: ~37 songs, 8 films, 1 TV, 1 stage | community | wiki | api (SPARQL) | structured | yes (CC0) |
| en.wikipedia discography + song category | ~60 songs; ~30 song articles | secondary | wiki | crawlable | semi | yes (facts) |
| pt.wikipedia Categoria:Canções de Tom Jobim | song articles | secondary | wiki | crawlable (429s from cloud) | semi | yes |
| Instituto Antonio Carlos Jobim archive (jobim.org) | scores, manuscripts, phonograms, home recordings | primary (family institute) | jobim_institute | unavailable from cloud; robots.txt unread | semi | ask first |
| Dicionário Cravo Albin da MPB | works and discography per artist | careful secondary | cravo_albin | unavailable from cloud | semi | facts only |
| Discogs | releases with credits | community | discogs | api | structured | yes; enrich only (composer over-attribution) |
| SecondHandSongs | originals and covers | careful secondary | secondhandsongs | unavailable (robots) | structured | no |
| ECAD | most-performed ranking, cover counts | collecting society | ecad | press releases only | prose | yes (facts) |
| JazzStandards.com | 12 standards with essays | expert | jazzstandards | unavailable from cloud | prose | facts |
| Last.fm, YouTube | listening data | aggregators | own | api (keys) | structured | counts |

## Registers

- Tiers A-C: no published complete works catalogue was found. The Instituto Antonio Carlos Jobim archive (https://www.jobim.org/jobim) holds 734 manuscripts and 1,207 score items with browse-by-title, and is the best register candidate; access from the PC to be checked. A print songbook (Chediak's Songbook Tom Jobim, Jobim Music's Cancioneiro) may serve as a checksum if the user owns one (unconfirmed). Until then, completeness rests on MusicBrainz plus Wikipedia/Wikidata (two lineages) with the archive estimate of 400+ as checksum.
- Tier B: Wikidata films plus the discography's soundtracks; small enough to check by hand.

## Popularity signals

| Dimension | Signals available |
| --- | --- |
| Contemporary | Grammys (1965 Record of the Year "The Girl from Ipanema"), US charts for albums (discography page) |
| Enduring | Wikipedia articles, reissues, Last.fm, YouTube, ECAD most-performed ranking (2004-14: Garota de Ipanema, Wave, Eu Sei Que Vou Te Amar, Chega de Saudade), JazzStandards |
| Penetration | covers (Garota de Ipanema ~240 re-recordings per ECAD; SecondHandSongs reference only), film/TV use |
| Esteem | Grammy Hall of Fame, expert posts; no gem list found |

Expert lists (`expert_lists.tsv`): uDiscover "20 Brazilian Classics" (best_of), Classic Rock History top 10 (best_of), JazzStandards biography (best_of), ECAD most performed (best_of). No `gem_list`.

## Open questions

See the pack's `open_questions` (7 items, each with a recommended default): performer tier, foreign-lyric versions, posthumous inéditas, the `wikidata_films` filter, access to jobim.org and Cravo Albin, a print register, and gem lists.
