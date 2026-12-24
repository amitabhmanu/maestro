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


def test_text_of_plain():
    assert d.text_of("Lp x".encode()) == "Lp x"
