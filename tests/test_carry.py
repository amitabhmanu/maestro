"""Reusing the user's duplicate decisions from another store."""

import psycopg
from test_resolve import song

from maestro.carry import carry
from maestro.resolve import decide_pair, queue_review


def _open(s):
    return s.conn.execute("SELECT count(*) AS n FROM review_item WHERE status = 'open'").fetchone()["n"]


def test_carries_only_the_users_rulings_on_the_same_records(store_for):
    old, new = store_for("rafi"), store_for("rafi")
    o = {x: song(old, "hfgk_online", x, f"Song {x}") for x in "abcdef"}
    new_first = song(new, "hfgk_online", "zz", "Shift the ids")
    n = {x: song(new, "hfgk_online", x, f"Song {x}") for x in "fedcba"}
    assert new_first and o["a"] != n["a"]
    decide_pair(old, o["a"], o["b"], "merge")
    decide_pair(old, o["c"], o["d"], "distinct")
    old.merge_entities(o["e"], o["f"], "the matcher, not the user", source_id="claude")
    for x, y in ("ab", "cd", "ef", "ad"):
        queue_review(new, "unit_near_title", [n[x], n[y]], {})
    with psycopg.connect(old.conn.info.dsn, password=old.conn.info.password, autocommit=True) as conn:
        assert carry(new, {"old": conn}, dry_run=True) == {"merge": 1, "distinct": 1, "open": 2} and _open(new) == 4
        assert carry(new, {"old": conn}) == {"merge": 1, "distinct": 1, "open": 2}
    assert _open(new) == 2
    claim = new.conn.execute("SELECT value FROM claim WHERE field = 'same_as' AND source_id = 'user'").fetchone()
    assert "old" in claim["value"]["reason"]
