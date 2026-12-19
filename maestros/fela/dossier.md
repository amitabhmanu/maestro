# Fela Kuti: profiler dossier

*Profiled 17 Dec 2026 (profiler subagent, stages 1-3 and 5; no dry run, no user questions asked). Pack version 1, draft.*

## Identity

| Field | Value | Source |
| --- | --- | --- |
| Wikidata | Q313868 (only human candidate from `maestro-identify "Fela Kuti"`) | https://www.wikidata.org/wiki/Q313868 (SPARQL, query.wikidata.org) |
| MusicBrainz | 6514cffa-fbe0-4965-ad88-e998ead8a82a | https://musicbrainz.org/ws/2/artist/6514cffa-fbe0-4965-ad88-e998ead8a82a?inc=aliases+url-rels+artist-rels&fmt=json |
| Discogs | 19812 (Wikidata P1953) | Wikidata SPARQL; https://www.discogs.com/artist/19812 linked from MusicBrainz |
| VIAF / ISNI / BnF | 46902663 / 0000000079941436 / 13190854r | Wikidata SPARQL (P214, P213, P268) |
| Other | AllMusic mn0000138833, Apple Music 55088, LC n83065529, GND 123843324 | Wikidata; MusicBrainz url-rels |
| Born / died | 15 Oct 1938, Abeokuta (Q206484) / 2 Aug 1997, Lagos (Q8673) | Wikidata P569, P570, P19, P20 |
| Work period | 1958-1997 (Wikidata P2031/P2032) | Wikidata SPARQL |
| Name variants | Fela Anikulapo Kuti, Fela Ransome-Kuti, Olufela Olusegun Oludotun Ransome-Kuti, Anikulapo Kuti, Fela, フェラ・クティ; credits "Fela Ransome-Kuti & Africa '70", "Fela & Egypt 80", "Fela Ransome Kuti and His Koola Lobitos" | MusicBrainz aliases; release artist credits (release?artist=dc45f2dc…) |
| Home city | Lagos (`lagos` in `maestros/atlas/lexicon/places.tsv`, Q8673) | places.tsv line 183 |

Bands (MusicBrainz artist ids, "founder"/"member of" relations): Koola Lobitos 0caf8763 (3 release groups), Nigeria 70 517e8c0e (0), Africa 70 dc45f2dc (63), Egypt 80 b1196ced (20), Fela Ransome-Kuti Quintet 473cecf3.

Namesakes ruled out (none share the name in Wikidata):

- Femi Kuti (MB 702d2b90), Seun Kuti (MB 02e5d1fe, leads Egypt 80 since 1997), Yeni Anikulapo-Kuti: his children, different people.
- Fehler Kuti (MB 0b28b553): a project named after him.
- Funmilayo Ransome-Kuti: his mother, activist.

## Career and roles

Source: https://en.wikipedia.org/wiki/Fela_Kuti

- 1958: to London (Trinity College of Music, trumpet); forms Koola Lobitos, jazz-highlife.
- 1963: back in Lagos, re-forms Koola Lobitos; radio producer at the Nigerian Broadcasting Corporation.
- 1969: ten months in Los Angeles; band renamed Nigeria 70; LA session later issued as *The '69 Los Angeles Sessions* (*Fela Fela Fela*, 1970).
- 1970s: Africa 70 with drummer and musical director Tony Allen; Kalakuta Republic commune and recording studio; the Afrika Shrine; *Fela's London Scene* (1971, London), *Live!* with Ginger Baker (1971); peak output 1972-1977 (37 of 63 discography rows are 1970s).
- 1979-80: Allen and most of the band leave; Lekan Animashaun leads the new Egypt 80; first Egypt 80 album *Black President* (Feb 1981).
- 1980s: Egypt 80 albums and US/Europe tours; *Beasts of No Nation* (1989).
- 1990s: output slowed and stopped (*Underground System* 1992; *Buy America* 1996 in the discography). Died 1997.

Roles: composer and arranger of essentially all his songs, lead singer, saxophone and keyboards (also trumpet, guitar, drums). Rough share: composer ~100% of canon songs; singer on most (some instrumentals); guest instrumentalist on a few others' records (Stratavarious 1972, Music of Many Colours with Roy Ayers 1980). Acting and activism out of scope.

## Output structure

An original album usually holds one or two long songs, often one per LP side, each with a B-side or companion song (Wikipedia discography notes: "*Zombie* b/w Mister Follow Follow", "*Expensive Shit* b/w Water No Get Enemy"). The same songs recur as live recordings (Berlin Jazz Festival 1978, Live in Amsterdam 1983, Live in Detroit 1986) and on reissues: Universal France remastered 45 albums on 26 CDs (1999), Wrasse repackaged the same 26 CDs (2005), Knitting Factory re-released the 45 titles (2009-2013), and the estate's Complete Works box holds 51 albums on 29 CDs.

Unit: the song (composition); versions: recording and release. Container: the original album, whose full track list is known. Compilations and 2-in-1 CDs are never containers of new songs. Recording places for the atlas: Lagos studios (most), Los Angeles 1969, London 1971 (*Fela's London Scene*), live venues (Berlin 1978, Amsterdam 1983, Detroit 1986); else the home city Lagos.

## Published counts (checksum candidates)

| Scope | Count | Source |
| --- | --- | --- |
| Albums in The Complete Works box | 51 (on 29 CDs) | https://felakuti.com/products/325804-the-complete-works-of-fela-anikulapo-kuti/201093963-cd-boxset |
| Albums Universal remastered 1999 | 45 (on 26 CDs) | https://en.wikipedia.org/wiki/Fela_Kuti |
| Rows in Wikipedia discography | 63 (1970s 37, 1980s 16, 1990s 4, after 2000 6) | https://en.wikipedia.org/wiki/Fela_Kuti_discography |
| "more than 40 albums" | 40+ | https://www.treblezine.com/the-best-fela-kuti-songs-greatest-hits/ |
| MusicBrainz (17 Dec 2026) | 118 release groups (46 album, 51 compilation, 2 soundtrack), 383 releases, 477 recordings, 61 works | MusicBrainz ws/2 browse counts |

No published count of songs exists; with one or two songs a side, Tier A is roughly 100-150 songs (estimate, not a checksum).

## Collaborators

| Role | Most frequent |
| --- | --- |
| Drummer, musical director | Tony Allen (Africa 70, 1970s) |
| Band leader after 1979 | Lekan Animashaun (Egypt 80, baritone sax) |
| Guests | Ginger Baker (Live!, Stratavarious), Roy Ayers (Music of Many Colours), Bobby Tench (Stratavarious) |

Source: https://en.wikipedia.org/wiki/Fela_Kuti

## Attribution risks

- **Core extractor gap:** `release?track_artist=` (all the core MusicBrainz extractor reads) returns only releases where Fela is not the release artist: 156 releases, 79 of the first 100 Various Artists compilations, none of his own albums (Zombie, Expensive Shit, Gentleman, Shakara absent). His own albums are under `release?artist=` (383). Some albums are credited to the band ids (Africa 70, Egypt 80) alongside him.
- **Sample credits:** MusicBrainz works under his name include works that sample him ("Ten Crack Commandments", "Let Nas Down", "Funky Black President (Soul Mates remix)"). Not his songs.
- **Reissue years:** 2-in-1 CDs and the 1999/2005/2009 reissue programmes; first-issue years must come from the Nigerian original (Discogs enrich). `reissues_after: 1997`.
- **Live versions and part numbers:** "Part 1 & 2", "Part 2", "(Edit)", "(Original 45 Version)", "1975 version" of one song (Na Poi), live re-recordings: versions, not units.
- **Spellings:** Yoruba and pidgin titles vary ("Je'Nwi Temi"/"Je'Nmi Temi", "Upside Down"/"Up Side Down", "Shuffering and Shmiling").
- **Family:** Femi and Seun Kuti record his songs; Seun Kuti & Egypt 80 uses his band's name.

## Sources

| Source | Coverage | Authority | Lineage | Access | Structure | Publishable |
| --- | --- | --- | --- | --- | --- | --- |
| Wikipedia "Fela Kuti discography" | Albums 1970-2012 with A/B sides | secondary wiki, few citations | wiki | crawlable | semi (wikitable) | yes (CC BY-SA facts) |
| The Complete Works box (estate, 51 albums) | All albums | primary (rights holder) | estate | print (booklet) | structured | facts yes |
| MusicBrainz | releases, recordings, works | community database | musicbrainz | api (1 rps) | structured | yes (CC0) |
| Discogs 19812 | every issue, labels, catalogue numbers | community database | discogs | api, token now required (401 without, 17 Dec 2026) | structured | facts yes |
| Wikidata | identity, album items | community | wiki | api (SPARQL) | structured | yes (CC0) |
| fela.net, rootsworld, Endo (nagoya-u) discographies | fan discographies linked from MusicBrainz | fan | unknown | not reachable from this environment (proxy) | semi | to check |
| Last.fm, YouTube (two official channels UCiSx_RyMYooNKnxTl80983w, UCoFUl09hePTptc4UOSISC9Q) | popularity | streaming data | own | api (keys) | structured | counts only |

## Registers

- **Tier A:** no fetchable complete register. The estate's Complete Works box (51 albums) is the ground truth for albums but its track list must be read from the box; the Wikipedia discography (63 rows with sides) is the independent check and the practical spine once a pack extractor reads it. MusicBrainz releases are the second lineage once the core extractor can browse `release?artist=`.
- **Tier B:** no register; archival releases after 1997 (Live in Detroit 1986, Koola Lobitos 64-68, Lagos Baby 1963-1969) from MusicBrainz and the Wikipedia discography; estimate.
- **Tier C:** report only.

## Popularity signals

| Dimension | Signals available |
| --- | --- |
| Contemporary | none online (no Nigerian 1970s charts found) |
| Enduring | reissues (many programmes), Wikipedia song articles (e.g. "Zombie (Fela Kuti song)"), Last.fm, YouTube official channels |
| Penetration | covers and samples (WhoSampled linked from MusicBrainz), film and game use (Zombie and Sorrow Tears and Blood in GTA IV) |
| Esteem | Rock and Roll Hall of Fame 2026; Grammy Lifetime Achievement 2026; Rolling Stone 200 Greatest Singers #188 (2023); expert lists below |

Expert lists (`expert_lists.tsv`): Afropop Worldwide "five classic non-classics" (gem_list candidate: "five lesser-known Fela tunes"), Treble 10 best (best_of), OkayAfrica 10 best (best_of, not fetched). Sources: https://afropop.org/articles/happy-birthday-fela-five-classic-non-classics, https://www.treblezine.com/the-best-fela-kuti-songs-greatest-hits/.

## Open questions

See `open_questions` in `maestro.yaml` (each with a recommended default). Main ones: core MusicBrainz extractor needs a `release?artist=` mode; a pack extractor for the Wikipedia discography; MusicBrainz works polluted by sample credits; post-1997 archival songs in Tier B.
