from maestro.extractors import diaz_ayala as d

PAGE = """
                             CELIA CRUZ

La Habana, 21/10/1925. Cantante. Lp de 1981 en su biografía.

Ver: Sonora Matancera                                                      MD – Orq. Mil Diez

9155 ca. 1963 S 8109   NY Espinita / b               Ñ.Jiménez    RH
9671 05/59 S 7966 NY No te importe saber / b                  RT     JC
                       NY No quiero llorar / mer     L. Bermúdez        VV
1947 Lima 503 CU Ocanasordi / gu                C. Kessell     GM

Lp Tico 1143 “Celia Cruz – Son con guaguancó” 1966. Producido por Al
Santiago, reeditado en 1992.

   Bemba colorá / gu-mb                         JCF                           MS
   Así empezó el son-montuno/salsa Luis Cruz

Lp Tico 1423 “A todos mis amigos” Editado en 1978. Una recopilación.

   Burundanga / gu                              OBM

CD RMM “Azúcar negra” Grabado en Madrid, Miami y Santo Domingo 1993.

   Sazón / salsa                                 JB

                                       CRUZ Y LEÓN

1950 S 1 CU Otro / b
"""


def test_section_and_parse():
    lines = d.section(PAGE, "Celia Cruz")
    tracks = {t["title"]: t for t in d.parse(lines)}
    assert tracks["Espinita"]["year"] == 1963 and tracks["Espinita"]["place"] == "New York"
    assert tracks["No te importe saber"]["date"] == "1959-05"
    assert tracks["No quiero llorar"]["year"] == 1959  # shares the side above's date
    assert tracks["Ocanasordi"]["place"] == "Cuba"
    assert tracks["Bemba colorá"]["year"] == 1966  # the header's earliest year, not the reissue's
    assert tracks["Así empezó el son-montuno"]["year"] == 1966
    assert "Burundanga" not in tracks  # a compilation gives no year
    assert tracks["Sazón"]["year"] == 1993 and tracks["Sazón"]["place"] == "Madrid"
    assert "Otro" not in tracks  # the next artist's entry


GROUP = """
                             SONORA MATANCERA

CC – Celia Cruz              DS – Daniel Santos

1767  12/15/50  S 7076 CU     Cao cao maní picao / gu     JCM       CC
               LP ECO 25974                               F. Santana CC
1768  12/15/50  S 7076 CU     Mata siguaraya / afro       L. Frías  CC
1957  12/15/51  S 7160 CU     El pai y la mai / seis chorreao  DS           CC,BG
1958  12/16/51  S 7161 CU     Dos gardenias / b           IC        DS

                             SEPTETO MATANCERO
"""


def test_group_entry_by_singer():
    tracks = {t["title"]: t for t in d.parse(d.section(GROUP, "Sonora Matancera"), ["CC"])}
    assert set(tracks) == {"Cao cao maní picao", "Mata siguaraya", "El pai y la mai"}
    assert tracks["Mata siguaraya"]["year"] == 1950  # the indented LP line is a reissue note
    assert tracks["Cao cao maní picao"]["date"] == "1950-12-15"


def test_text_of_plain():
    assert d.text_of("Lp x".encode()) == "Lp x"
