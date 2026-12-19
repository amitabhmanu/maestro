# Édith Piaf: profiler dossier

*Profiled 17 Dec 2026 (subagent pass, no questions asked; ~15 minutes of research). Pack version 1, draft.*

## Identity

| Field | Value | Source |
| --- | --- | --- |
| Wikidata | Q1631 | https://www.wikidata.org/wiki/Q1631 (via query.wikidata.org and `maestro-identify`) |
| MusicBrainz | 4f8ef4a3-40fa-46b5-8773-97686a8424f4 (2,262 recordings, 440 release groups, 352 works) | https://musicbrainz.org/ws/2/recording?artist=4f8ef4a3-40fa-46b5-8773-97686a8424f4&limit=1&fmt=json |
| Discogs | 156406 | Wikidata P1953; https://www.discogs.com/artist/156406 (MusicBrainz url-rel) |
| BnF | 13898453f | Wikidata P268 |
| ISNI | 0000000368643144 (Wikidata also holds 000000012136707X) | Wikidata P213 |
| VIAF | disputed: Wikidata P214 141145970358932252843, MusicBrainz http://viaf.org/viaf/64192849; left null | both above |
| DAHR | 337595 | Wikidata P4457; https://adp.library.ucsb.edu/names/337595 |
| Encyclopédisque | artiste 3698 | MusicBrainz url-rels |
| Born / died | 19 Dec 1915, Paris / 10 Oct 1963 (Plascassier, Grasse; announced in Paris 11 Oct) | Wikidata P569/P570; https://fr.wikipedia.org/wiki/%C3%89dith_Piaf |
| Name variants | Édith Giovanna Gassion (birth name), La Môme Piaf, The Little Sparrow, La Señora Piaf | Wikidata P1477 and aliases |

Namesakes ruled out:

- Q23638215: an artwork by Lisbeth Delisle titled "Édith Piaf", not a person (Wikidata label search).

## Career and roles

- 1935-1946 Polydor (artistic direction Jacques Canetti 1935-37, Pierre Bourgeois 1940-41, Georges Meyerstein-Maigret 1941-46); October 1946 to Columbia (Pathé-Marconi) under Bourgeois; from 1959 Gilbert Edward Cross (EMI) until her death; some Philips pressings from 1956 (https://fr.wikipedia.org/wiki/%C3%89dith_Piaf, "Enregistrements").
- Active 1935-1963 (fr.wikipedia infobox; en.wikipedia says 1929-1963, counting street singing).
- Roles: singer (essentially all recorded output); lyricist: passed the SACEM exam Feb 1944, wrote 87 songs, first "Il y a des amours" (1940), last "Le Chant d'amour" (1963), incl. La Vie en rose and Hymne à l'amour (fr.wikipedia "Parolière"). Wrote "What Can I Do?" (1947) premiered by Montand (https://en.wikipedia.org/wiki/%C3%89dith_Piaf). Actor (films such as Montmartre-sur-Seine, 1941): out of scope; its songs are in.

## Output structure

78s, then EPs and LPs; studio sessions with matrix numbers; live Olympia/Carnegie recordings; radio sessions; film songs. Posthumous first issues: 1993 Polydor release of the 4 June 1946 broadcast "Neuf garçons et une fille chantaient" plus 24 titles; 2003 discovery of five unknown songs and 17 unreleased versions among ~20,000 Polydor matrices given to the BnF (fr.wikipedia "Enregistrements").

Unit = song (recordings and releases are versions): she re-recorded songs across labels and live, and compilations reuse the masters. Container = session, but no fetchable session register exists, so `container_has_full_listing: false` for now.

## Published counts (checksum candidates)

| Scope | Count | Source |
| --- | --- | --- |
| EMI L'Intégrale/Complete, 20 CD (2007) | 413 songs | https://en.wikipedia.org/wiki/%C3%89dith_Piaf (discography) |
| Songs she wrote | 87 | https://fr.wikipedia.org/wiki/%C3%89dith_Piaf |
| Wikipedia list of songs recorded, 1933-1963 | 306 rows (1930s 48, 1940s 82, 1950s 106, 1960s 70; 12 marked as film songs), counted 17 Dec 2026 | https://en.wikipedia.org/wiki/List_of_songs_recorded_by_%C3%89dith_Piaf |
| DAHR matrices 1941-1955 | 123 | https://adp.library.ucsb.edu/names/337595 |
| Encyclopédisque records (1949 on) | 197 | http://www.encyclopedisque.fr/artiste/3698.html |
| 45worlds records, all formats | 54 | https://mail.45worlds.com/78rpm/artist/edith-piaf/all/2 |
| MusicBrainz | 2,262 recordings, 440 release groups, 352 works | MusicBrainz API (17 Dec 2026) |
| Songs with the Compagnons de la chanson | "une douzaine" | fr.wikipedia |

## Collaborators

| Role | Most frequent |
| --- | --- |
| Composers | Marguerite Monnot ("a collaborator throughout Piaf's life", en.wikipedia), Michel Emer (L'Accordéoniste), Charles Dumont (protégé, fr.wikipedia), Norbert Glanzberg (pianist, en.wikipedia) |
| Lyricists | Raymond Asso, Henri Contet ("l'un de ses paroliers fétiches", fr.wikipedia), Georges Moustaki (protégé) |
| Conductor | Robert Chauvigny (DAHR Columbia UK matrix CLX2633, https://adp.library.ucsb.edu/index.php/matrix/refer/2000388429) |
| Co-singers | Les Compagnons de la chanson (Les Trois Cloches), Paul Meurisse (duo at the ABC), Yves Montand |

## Attribution risks

- Lyricist credits: she wrote 87 songs (fr.wikipedia) but credits for words and music differ between sources and editions (not checked song by song in this pass). Keep each source's credit as a claim; `roles.in_scope` counts lyricist only where a source credits her.
- Many cover and tribute albums ("chante Piaf") and soundalikes on MusicBrainz/Discogs: keep only recordings credited to her.
- Live and studio recordings of the same song, and English/German versions, are versions, not new songs.
- Compilations and posthumous remasters carry late dates: `reissues_after: 1964`.
- Pre-1935 items in the Wikipedia list (1933 "Entre Saint-Ouen et Clignancourt", 1934 "L'Étranger") are repertoire, not records: check before counting.

## Sources

| Source | Coverage | Authority | Lineage | Access | Structure | Publishable |
| --- | --- | --- | --- | --- | --- | --- |
| MusicBrainz | releases, recordings, works, all years | careful community DB | musicbrainz | api (1 req/s) | structured | yes (CC0) |
| Discogs | releases with catalogue numbers | community DB | discogs | api, now needs `DISCOGS_TOKEN` (unauthenticated call refused, 17 Dec 2026) | structured | facts yes |
| en.wikipedia List of songs recorded | 306 songs by year | secondary, under-cited | wiki | crawlable | semi (table) | yes |
| fr.wikipedia Édith Piaf | career, lyricist count, labels | secondary | wiki | crawlable | prose | yes |
| Encyclopédisque | 197 French records 1949 on; separate 78 rpm page 1936-1954 | careful collector DB | encyclopedisque | crawlable (robots.txt disallows only /disque.html and /artiste.html) | semi | facts yes |
| DAHR (UCSB) | 123 matrices 1941-1955 | primary (label ledgers) | columbia_ledgers | unavailable (WAF): user saves View All page | structured | yes |
| data.bnf.fr | only 1 work with Piaf as creator | national library | bnf | api | structured | yes |
| L'Intégrale (EMI 2007) | 413 songs | label box set | emi | print | booklet | facts yes |
| Last.fm, YouTube | popularity | modern listening | own | api (keys) | structured | counts only |

Not reached: fr.wikipedia "Discographie d'Édith Piaf" does not exist (404); 45worlds/45cat (lists 54 records, not checked for robots).

## Registers

- Tier A (issued songs): no online complete register. EMI's L'Intégrale (413 songs) is the ground truth if the user owns or can read its booklet; MusicBrainz is the structured spine, checked against the Wikipedia list (306), Encyclopédisque (records) and DAHR (1941-1955 matrices). Two independent lineages exist (musicbrainz, wiki) plus encyclopedisque and DAHR once extractors or imports exist.
- Tier B (live, radio, posthumous first issues): MusicBrainz live releases only; estimate.
- Tier C (written for others, lost): fr.wikipedia's 87-song lyricist count and SACEM (unavailable) only; report only.

## Popularity signals

| Dimension | Signals available |
| --- | --- |
| Contemporary | singles; no national French chart before the mid-1950s (not verified this pass) |
| Enduring | reissues (derived), Wikipedia song articles, Last.fm, YouTube (official channel youtube.com/user/EdithPiaf, MusicBrainz url-rel) |
| Penetration | covers (SecondHandSongs artist 10156, MusicBrainz url-rel), film/TV use |
| Esteem | Grammy Hall of Fame: La Vie en rose, 1998 (en.wikipedia) |

Expert lists: none with gem intent found in a short search (results were streaming playlists and lyric sites); `expert_lists.tsv` not written.

## Open questions

See the pack's `open_questions` (each with a recommended default).
