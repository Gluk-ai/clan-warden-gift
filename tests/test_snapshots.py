"""Raw war snapshots: a live war is overwritten, an ended war is frozen."""

import json

import pytest

from clanwarden.coc.models import War
from clanwarden.db import Database
from tests.factories import war_json


@pytest.fixture
async def db(tmp_path):
    database = Database(tmp_path / "snapshots.db")
    await database.connect()
    yield database
    await database.close()


async def stored(db: Database) -> tuple[str, dict]:
    async with db.conn.execute("SELECT state, body FROM war_snapshots") as cur:
        rows = await cur.fetchall()
    assert len(rows) == 1
    state, body = rows[0]
    return state, json.loads(body)


async def test_live_war_is_overwritten_on_every_poll(db):
    await db.save_war_snapshot(War.from_api(war_json("inWar")))
    await db.save_war_snapshot(War.from_api({**war_json("inWar"), "_poll": 2}))

    state, body = await stored(db)
    assert state == "inWar"
    assert body["_poll"] == 2


async def test_ended_war_is_never_overwritten(db):
    await db.save_war_snapshot(War.from_api({**war_json("warEnded"), "_poll": 1}))
    # The same war seen again later, even in a stale "inWar" view, must not replace it.
    await db.save_war_snapshot(War.from_api({**war_json("inWar"), "_poll": 9}))

    state, body = await stored(db)
    assert state == "warEnded"
    assert body["_poll"] == 1


async def test_a_war_without_raw_data_is_skipped(db):
    war = War.from_api(war_json("inWar"))
    no_raw = War(**{**war.__dict__, "raw": None})
    await db.save_war_snapshot(no_raw)

    async with db.conn.execute("SELECT COUNT(*) FROM war_snapshots") as cur:
        (count,) = await cur.fetchone()
    assert count == 0
