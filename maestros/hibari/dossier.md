# Hibari Misora (美空ひばり): profiler dossier

*Profiled 17 Dec 2026. Pack version 1 (draft).* Sources fetched 17 Dec 2026: Wikidata (maestro-identify and SPARQL), MusicBrainz API, ja.wikipedia [美空ひばり](https://ja.wikipedia.org/wiki/美空ひばり), en.wikipedia [Hibari Misora](https://en.wikipedia.org/wiki/Hibari_Misora). Not reachable from the cloud session: misorahibari.com, oricon.co.jp, uta-net.com, jmdb.ne.jp (proxy refused); api.discogs.com answered 401 without a token.

## Identity

| Field | Value | Source |
| --- | --- | --- |
| Wikidata | Q147811 | https://www.wikidata.org/wiki/Q147811 |
| MusicBrainz | ebb2a572-3424-4e2c-b468-102c4308e4c3 (aliases Misora Hibari, みそら ひばり, 美空ひばり, 美空云雀) | https://musicbrainz.org/artist/ebb2a572-3424-4e2c-b468-102c4308e4c3 |
| Discogs | 530632 (Wikidata P1953; MusicBrainz url-rel) | https://www.discogs.com/artist/530632 |
| VIAF / ISNI / BnF / NDL | 102905455 / 0000000114629959 / 166783278 / 00043908 | Wikidata Q147811 |
| Apple Music | 75493933 (P2850) | Wikidata Q147811 |
| Born / died | 29 May 1937, Yokohama (P19 Q1141223) / 24 Jun 1989, Tokyo (P20) | Wikidata; MusicBrainz life-span |
| Birth name | 加藤和枝 (Katō Kazue) | Wikidata P1477 |
| Work period | 1945-1989 | Wikidata P2031/P2032 |
| Label | Nippon Columbia (P264), debut single 河童ブギウギ, A570, 10 Aug 1949 | Wikidata; ja.wikipedia #シングル |

Namesakes ruled out:

- Q11609322: Japanese silent film actress born 1923 with the same stage name; ruled out (earlier generation, actor only, no MusicBrainz id).

## Career and roles

- 1945-1949: child singer at amateur contests; film debut のど自慢狂時代 (Daiei, Mar 1949); record debut 河童ブギウギ (B-side, Jul/Aug 1949) at 11; 悲しき口笛 (1949 film and song) sold 450,000, then a record (ja.wikipedia 生涯).
- 1950s: boogie, mambo, child-star film songs (東京キッド, リンゴ追分 1952, お祭りマンボ 1952); 165 singles in the decade; mentor 川田晴久; 三人娘 with 江利チエミ and 雪村いづみ.
- 1960s: enka and kayōkyoku peak: 柔 (1964, Japan Record Award 1965), 悲しい酒 (1966), 真赤な太陽 (1967); 79 singles; Kōhaku every year to 1972.
- 1970s-1989: fewer hits, wide repertoire (folk and pop writers such as 岡林信康); 41 singles in the 1970s, 21 in the 1980s; illness 1987, comeback at Tokyo Dome 1988 (不死鳥コンサート); last single 川の流れのように (Akimoto/Mitake, 1989); died 24 Jun 1989.
- Films: between 1949 and 1971 she appeared in 8 to 12 films a year (en.wikipedia); ja.wikipedia's 主な出演映画 lists about 160 films. Wikidata has 31 films with her as cast member.
- Roles: singer (the canon); actress (out of scope; her film songs are in); occasional lyricist (ja.wikipedia ひばりの作詞), kept as credits on songs she sang.

## Output structure

Nippon Columbia singles (SP from 1949, then EP) are the backbone: two sides, often a film theme on the A-side. Albums from 1958 (10-inch LPs, 歌は我が命 series 1967-1975, cover, self-cover, live and concept albums). She re-recorded old hits repeatedly. Unit = song; containers = records (schema `album`, a single's two sides as its full listing) with films joined through the single that issued their songs. Posthumous: new couplings in 1990, reissues continuing every 29 May, a few unreleased tapes (2003, 2012, 2016) and a 2019 AI-generated song.

## Published counts (checksum candidates)

| Scope | Count | Source |
| --- | --- | --- |
| Songs recorded in her career | 1,500 | ja.wikipedia (通算レコーディング曲数, section 死去) |
| Original songs | 517 | ja.wikipedia (オリジナル楽曲); same number as the 1989 box 美空ひばり大全集 |
| Songs recorded | 1,200 | en.wikipedia (lead, citing ref 7) |
| Single records in the table, 1949-1989 | 306 (rows 1-306; 369 rows to 2019) | ja.wikipedia #シングル, counted 17 Dec 2026 |
| Singles by decade (to 1989) | 1940s 2, 1950s 165, 1960s 79, 1970s 41, 1980s 21 | same table |
| Original albums listed | 39 | ja.wikipedia #オリジナル・アルバム |
| Kōhaku appearances | 17 (1954, 1957-1972) | ja.wikipedia #NHK紅白歌合戦出場歴 |
| Physical sales (all formats, to May 2019) | ~117 million | ja.wikipedia (Nippon Columbia, 2019) |
| MusicBrainz | 964 recordings, 46 release groups, 78 releases, 38 works | MusicBrainz API, 17 Dec 2026 |
| Wikidata | 65 items with performer Q147811; 31 films with cast Q147811 | query.wikidata.org, 17 Dec 2026 |

The brief's "~1,500 songs" and "517" are confirmed by ja.wikipedia; "517 singles" is not: 517 is the count of original songs, and the singles table has 306 records to 1989.

## Collaborators

| Role | Most frequent |
| --- | --- |
| Composers | 古賀政男 (柔, 悲しい酒), 船村徹, 万城目正, 原六朗, 服部良一, 遠藤実, 見岳章 (川の流れのように), 岡林信康 |
| Lyricists | 秋元康 (川の流れのように, 1989), 石本美由起 |
| Co-singers | 川田晴久 (mentor), 鶴田浩二 and 近江俊郎 (duet singles 1951), 江利チエミ, 雪村いづみ |

All from ja.wikipedia mentions; counts per collaborator come only once the canon is built. Not found in fetched pages: 米山正夫, 西條八十, Takeo Watanabe (confirm from credits).

## Attribution risks

- Romanisation: Misora Hibari / Hibari Misora; titles in kanji, kana and Hepburn with and without macrons (Jūtō, Yawara); Western sources translate titles (Kawa no Nagare no Yō ni / "Like the Flow of the River").
- Re-recordings: stereo remakes and self-cover albums of 1950s hits; MusicBrainz and Discogs mostly list CD compilations dated after 1990, which would mis-date songs without `reissues_after: 1990`.
- Split singles: early singles carry another artist's side (霧島昇, 池眞理子, 鶴田浩二, 藤山一郎・二葉あき子); only her side is hers.
- Posthumous: unreleased tapes first issued 2003-2016; the 2019 AI song 「あれから」 is not her recording.
- Namesake: Q11609322 (silent-film actress, 1923).

## Sources

| Source | Coverage | Authority | Lineage | Access | Structure | Publishable |
| --- | --- | --- | --- | --- | --- | --- |
| ja.wikipedia 美空ひばり | Singles 1949-2019 (A/B, dates, catalogue), albums, films, Kōhaku, awards, sales | careful secondary | jawiki | crawlable | semi (tables) | yes (CC BY-SA facts) |
| 1989 box 美空ひばり大全集 (517 songs) | Tier A originals | primary (label) | columbia | print | structured | facts yes |
| misorahibari.com (official) | full discography and films | primary | official | unavailable here | unknown | facts yes |
| MusicBrainz | CD-era releases, 964 recordings | aggregator | musicbrainz | api | structured | yes (CC0) |
| Discogs | releases with catalogue numbers | aggregator | discogs | api (token) | structured | facts yes |
| Wikidata | 65 songs, 31 films | aggregator | wiki | api | structured | yes (CC0) |
| en.wikipedia | notable songs, film list by decade | secondary | wiki | crawlable | semi | yes |
| Oricon | singles chart from 1968 | primary chart | oricon | unavailable here | semi | facts yes |
| Last.fm, YouTube | modern listening | aggregator | own | api (keys) | structured | counts yes |

## Registers

- Tier A: the 1989 Nippon Columbia box 美空ひばり大全集 (517 originals, print) is the ground truth if its track list can be obtained; the ja.wikipedia singles table is a crawlable independent check (306 records to 1989, about 600 sides). The official site's discography is a second check once saved by hand.
- Tier B: no register; estimated from ja.wikipedia's album lists, MusicBrainz and Discogs (two lineages).
- Tier C: report only.

## Popularity signals

| Dimension | Signals available |
| --- | --- |
| Contemporary | single sales by song (Nippon Columbia figures 2000 and 2019 on ja.wikipedia), Kōhaku song each year 1954-1972, Japan Record Award (1960 singing award, 1965 grand prize for 柔, 1973 and 1976 special, 1989 special honour), Oricon from 1968 |
| Enduring | reissues, Wikidata/Wikipedia articles (65 song items), YouTube label channels, Last.fm |
| Penetration | covers; her songs sung on Kōhaku by others (ja.wikipedia section) |
| Esteem | awards; expert lists (none found yet) |

## Open questions

See `open_questions` in `maestro.yaml` (home city: tokyo recommended; register access; 1,500 vs 1,200; posthumous tapes Tier C; exclude the 2019 AI song; self-covers as versions; album covers Tier B; new extractors jawiki_singles, Kōhaku, JRA, Oricon; expert voices).
