"""SQLite storage.

SQLite is a deliberate choice: the bot runs as a single container on a small
VPS and writes a few dozen rows per minute. A separate Postgres would only
make installation harder. The schema is versioned with ``PRAGMA user_version``:
each migration is a step that runs exactly once.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import aiosqlite

from clanwarden.coc.models import War

MIGRATIONS: list[str] = [
    # 1: base schema
    """
    CREATE TABLE chats (
        chat_id         INTEGER PRIMARY KEY,
        clan_tag        TEXT,
        thread_id       INTEGER,
        remind_hours    INTEGER NOT NULL DEFAULT 3,
        notify_prep     INTEGER NOT NULL DEFAULT 1,
        notify_start    INTEGER NOT NULL DEFAULT 1,
        notify_remind   INTEGER NOT NULL DEFAULT 1,
        notify_end      INTEGER NOT NULL DEFAULT 1,
        mention_players INTEGER NOT NULL DEFAULT 1,
        autodelete_min  INTEGER NOT NULL DEFAULT 0,
        rules           TEXT,
        created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX idx_chats_clan ON chats (clan_tag);

    -- A player tag has exactly one owner, otherwise mentions and reminders
    -- would go to the wrong person. Taking over a tag requires a game token.
    CREATE TABLE links (
        player_tag   TEXT PRIMARY KEY,
        telegram_id  INTEGER NOT NULL,
        player_name  TEXT,
        verified     INTEGER NOT NULL DEFAULT 0,
        created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX idx_links_user ON links (telegram_id);

    CREATE TABLE users (
        telegram_id  INTEGER PRIMARY KEY,
        dm_reminders INTEGER NOT NULL DEFAULT 1,
        started_bot  INTEGER NOT NULL DEFAULT 0
    );

    -- Journal of delivered notifications. Thanks to it a restart never
    -- re-sends "the war has started".
    CREATE TABLE sent_events (
        target_id  INTEGER NOT NULL,
        war_key    TEXT NOT NULL,
        event      TEXT NOT NULL,
        sent_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (target_id, war_key, event)
    );
    """,
    # 2: interface language for groups and users (NULL = auto / default)
    """
    ALTER TABLE chats ADD COLUMN language TEXT;
    ALTER TABLE users ADD COLUMN language TEXT;
    """,
    # 3: war history for /stats. A war between two tracked clans is stored from
    # each side, hence clan_tag in the keys.
    """
    CREATE TABLE wars (
        war_key              TEXT NOT NULL,
        clan_tag             TEXT NOT NULL,
        opponent_tag         TEXT,
        opponent_name        TEXT,
        is_cwl               INTEGER NOT NULL,
        cwl_season           TEXT,
        team_size            INTEGER NOT NULL,
        stars                INTEGER NOT NULL,
        opponent_stars       INTEGER NOT NULL,
        destruction          REAL NOT NULL,
        opponent_destruction REAL NOT NULL,
        result               TEXT NOT NULL,
        ended_at             TEXT NOT NULL,
        PRIMARY KEY (war_key, clan_tag)
    );
    CREATE INDEX idx_wars_clan ON wars (clan_tag, ended_at);

    CREATE TABLE war_members (
        war_key         TEXT NOT NULL,
        clan_tag        TEXT NOT NULL,
        player_tag      TEXT NOT NULL,
        player_name     TEXT NOT NULL,
        townhall        INTEGER NOT NULL,
        attacks_allowed INTEGER NOT NULL,
        attacks_used    INTEGER NOT NULL,
        stars           INTEGER NOT NULL,
        triples         INTEGER NOT NULL,
        destruction     REAL NOT NULL,
        PRIMARY KEY (war_key, clan_tag, player_tag)
    );
    CREATE INDEX idx_war_members_player ON war_members (player_tag);
    """,
    # 4: raw snapshots of every war we saw. A live war is overwritten on each
    # poll (the newest view wins); an ended war is frozen, so the final attacks
    # survive any later poll, including one after the next war has started.
    """
    CREATE TABLE war_snapshots (
        war_key    TEXT NOT NULL,
        clan_tag   TEXT NOT NULL,
        state      TEXT NOT NULL,
        fetched_at TEXT NOT NULL,
        body       TEXT NOT NULL,
        PRIMARY KEY (war_key, clan_tag)
    );
    """,
    # 5: a group can follow more than one clan (a main clan and its reserve).
    # chats.clan_tag stays the primary clan; extra clans live here.
    """
    CREATE TABLE chat_clans (
        chat_id   INTEGER NOT NULL,
        clan_tag  TEXT NOT NULL,
        PRIMARY KEY (chat_id, clan_tag)
    );
    """,
    # 6: user languages used to be copied from the Telegram app; forget those copies so
    # everyone starts from the default. /language sets a choice again.
    "UPDATE users SET language = NULL;",
    # 7: a player's own time zone for personal reminders (NULL = the clan's, Kyiv)
    "ALTER TABLE users ADD COLUMN timezone TEXT;",
    # 8: players the group has kicked from its clans, so that a return doesn't go unnoticed
    """
    CREATE TABLE kicked (
        chat_id     INTEGER NOT NULL,
        player_tag  TEXT NOT NULL,
        player_name TEXT NOT NULL,
        reason      TEXT NOT NULL,
        added_at    TEXT NOT NULL,
        PRIMARY KEY (chat_id, player_tag)
    );
    """,
    # 9: the reminder about attacks left in a Clan Capital raid weekend
    "ALTER TABLE chats ADD COLUMN notify_raid INTEGER NOT NULL DEFAULT 1;",
    # 10: only ids, fetch current names and membership from Telegram at audit time.
    "CREATE TABLE seen_members (chat_id INTEGER, user_id INTEGER, PRIMARY KEY(chat_id,user_id));",
    # 11: admin-entered hints are never account links.
    """CREATE TABLE audit_hints (
        id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER NOT NULL,
        name TEXT NOT NULL, nick TEXT NOT NULL, user_id INTEGER,
        UNIQUE(chat_id,name,nick), UNIQUE(chat_id,user_id)
    );""",
    # 12: command cleanup is independent of the reply timer.
    "ALTER TABLE chats ADD COLUMN delete_commands INTEGER NOT NULL DEFAULT 1;",
]

ROLLCALL = "rollcall"  # persistent keyboards can outlive the notification journal
LEFT = "left"  # the journal's "war" for questions about players who left; the event is the tag
AWAY = "away"  # the same for blacklisted players seen outside the clans: their return is news

CHAT_TOGGLES = (
    "notify_prep",
    "notify_start",
    "notify_remind",
    "notify_end",
    "notify_raid",
    "mention_players",
    "delete_commands",
)


@dataclass(frozen=True)
class ChatSettings:
    chat_id: int
    clan_tag: str | None
    thread_id: int | None
    remind_hours: int
    notify_prep: bool
    notify_start: bool
    notify_remind: bool
    notify_end: bool
    notify_raid: bool
    mention_players: bool
    delete_commands: bool
    autodelete_min: int
    rules: str | None
    language: str | None

    @classmethod
    def from_row(cls, row: aiosqlite.Row) -> ChatSettings:
        return cls(
            chat_id=row["chat_id"],
            clan_tag=row["clan_tag"],
            thread_id=row["thread_id"],
            remind_hours=row["remind_hours"],
            notify_prep=bool(row["notify_prep"]),
            notify_start=bool(row["notify_start"]),
            notify_remind=bool(row["notify_remind"]),
            notify_end=bool(row["notify_end"]),
            notify_raid=bool(row["notify_raid"]),
            mention_players=bool(row["mention_players"]),
            delete_commands=bool(row["delete_commands"]),
            autodelete_min=row["autodelete_min"],
            rules=row["rules"],
            language=row["language"],
        )


@dataclass(frozen=True)
class WarRecord:
    wars: int
    wins: int
    losses: int
    ties: int
    opponent: str = ""  # of the latest war
    ended_at: str = ""


@dataclass(frozen=True)
class PlayerStats:
    """A player's totals over a set of wars."""

    tag: str
    name: str
    wars: int
    attacks_used: int
    attacks_allowed: int
    stars: int
    triples: int
    destruction: float

    @property
    def missed(self) -> int:
        return self.attacks_allowed - self.attacks_used

    @property
    def perfect(self) -> bool:
        """Every allowed attack was made and every one took three stars."""
        return self.triples == self.attacks_used == self.attacks_allowed > 0

    @property
    def avg_destruction(self) -> float:
        return self.destruction / self.attacks_used if self.attacks_used else 0.0


@dataclass(frozen=True)
class WarAttack:
    """One attack of our clan. Places on the war map are counted from the top."""

    tag: str
    name: str
    position: int
    target: int
    stars: int
    destruction: float
    cleanup: bool  # three stars on a base where clanmates had failed to take them
    number: int = 1  # the player's first or second attack of the war


@dataclass(frozen=True)
class WarAttendance:
    """Who took part in one finished war and how many attacks each player skipped."""

    ended_at: str
    members: dict[str, tuple[str, int, int]]  # tag → (name, attacks allowed, attacks missed)


@dataclass(frozen=True)
class Kicked:
    """A player the group has kicked; the bot warns when they show up in a war again."""

    tag: str
    name: str
    reason: str
    added_at: str


@dataclass(frozen=True)
class PlayerWar:
    """One war from a player's history."""

    opponent_name: str
    is_cwl: bool
    ended_at: str
    attacks_used: int
    attacks_allowed: int
    stars: int
    triples: int
    destruction: float


@dataclass(frozen=True)
class Link:
    player_tag: str
    telegram_id: int
    player_name: str | None
    verified: bool


class Database:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path) if str(path) != ":memory:" else path
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        if isinstance(self.path, Path):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA journal_mode=WAL")
        await self._conn.execute("PRAGMA foreign_keys=ON")
        await self._migrate()

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if not self._conn:
            raise RuntimeError("Database.connect() has not been called")
        return self._conn

    async def _migrate(self) -> None:
        async with self.conn.execute("PRAGMA user_version") as cur:
            (version,) = await cur.fetchone()
        for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
            # Together, so that a restart in between can't run the same migration twice.
            await self.conn.executescript(f"BEGIN;\n{script}\n;PRAGMA user_version = {number};\nCOMMIT;")
        await self.conn.commit()

    # --- chats ---

    async def get_chat(self, chat_id: int) -> ChatSettings | None:
        async with self.conn.execute("SELECT * FROM chats WHERE chat_id = ?", (chat_id,)) as cur:
            row = await cur.fetchone()
        return ChatSettings.from_row(row) if row else None

    async def serves_chat(self, chat_id: int) -> bool:
        """True for a group with a clan; for any group while none has connected one."""
        async with self.conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(chat_id = ?), 0) FROM chats WHERE clan_tag IS NOT NULL", (chat_id,)
        ) as cur:
            connected, this_one = await cur.fetchone()
        return not connected or bool(this_one)

    async def move_chat(self, old_id: int, new_id: int) -> None:
        """Telegram gives a group a new id when it becomes a supergroup."""
        for table, column in (
            ("chats", "chat_id"),
            ("chat_clans", "chat_id"),
            ("kicked", "chat_id"),
            ("seen_members", "chat_id"),
            ("audit_hints", "chat_id"),
            ("sent_events", "target_id"),
        ):
            await self.conn.execute(
                f"UPDATE OR REPLACE {table} SET {column} = ? WHERE {column} = ?", (new_id, old_id)
            )
        await self.conn.commit()

    async def observe_member(self, chat_id: int, user_id: int, present: bool = True) -> None:
        sql = (
            "INSERT OR IGNORE INTO seen_members VALUES (?,?)"
            if present
            else "DELETE FROM seen_members WHERE chat_id=? AND user_id=?"
        )
        await self.conn.execute(sql, (chat_id, user_id))
        await self.conn.commit()

    async def add_hints(self, chat_id: int, entries: list[tuple[str, str]]) -> int:
        async with self.conn.executemany(
            "INSERT OR IGNORE INTO audit_hints(chat_id,name,nick) VALUES (?,?,?)",
            [(chat_id, name, nick) for name, nick in entries],
        ) as cur:
            count = cur.rowcount
        await self.conn.commit()
        return count

    async def audit_hints(self, chat_id: int):
        async with self.conn.execute(
            "SELECT id,name,nick,user_id FROM audit_hints WHERE chat_id=? ORDER BY id", (chat_id,)
        ) as cur:
            return await cur.fetchall()

    async def resolve_hint(self, chat_id: int, entry: int, uid: int | None) -> bool:
        if uid is None:
            cur = await self.conn.execute(
                "DELETE FROM audit_hints WHERE chat_id=? AND id=?", (chat_id, entry)
            )
        else:
            cur = await self.conn.execute(
                "UPDATE OR IGNORE audit_hints SET user_id=? WHERE chat_id=? AND id=? AND user_id IS NULL",
                (uid, chat_id, entry),
            )
        await self.conn.commit()
        return cur.rowcount == 1

    async def audit_ids(self, chat_id: int) -> set[int]:
        async with self.conn.execute(
            "SELECT user_id FROM seen_members WHERE chat_id=? UNION SELECT telegram_id FROM links "
            "UNION SELECT user_id FROM audit_hints WHERE chat_id=? AND user_id IS NOT NULL",
            (chat_id, chat_id),
        ) as cur:
            return {row[0] for row in await cur.fetchall()}

    async def ensure_chat(self, chat_id: int) -> ChatSettings:
        await self.conn.execute("INSERT OR IGNORE INTO chats (chat_id) VALUES (?)", (chat_id,))
        await self.conn.commit()
        chat = await self.get_chat(chat_id)
        assert chat is not None
        return chat

    async def _update_chat(self, chat_id: int, column: str, value: object) -> None:
        # `column` only ever comes from the hard-coded callers below, never from user input.
        await self.ensure_chat(chat_id)
        await self.conn.execute(f"UPDATE chats SET {column} = ? WHERE chat_id = ?", (value, chat_id))
        await self.conn.commit()

    async def set_chat_clan(self, chat_id: int, clan_tag: str | None) -> None:
        await self._update_chat(chat_id, "clan_tag", clan_tag)

    async def connect_clan(self, chat_id: int, clan_tag: str) -> bool:
        """False if another group already has a clan; one statement, so two groups can't both win."""
        await self.ensure_chat(chat_id)
        cur = await self.conn.execute(
            "UPDATE chats SET clan_tag = ? WHERE chat_id = ? AND (clan_tag IS NOT NULL OR NOT EXISTS"
            " (SELECT 1 FROM chats WHERE clan_tag IS NOT NULL))",
            (clan_tag, chat_id),
        )
        await self.conn.commit()
        return cur.rowcount > 0

    async def set_chat_thread(self, chat_id: int, thread_id: int | None) -> None:
        await self._update_chat(chat_id, "thread_id", thread_id)

    async def set_chat_rules(self, chat_id: int, rules: str | None) -> None:
        await self._update_chat(chat_id, "rules", rules)

    async def set_chat_language(self, chat_id: int, language: str | None) -> None:
        await self._update_chat(chat_id, "language", language)

    async def toggle_chat_flag(self, chat_id: int, flag: str) -> None:
        if flag not in CHAT_TOGGLES:
            raise ValueError(f"Unknown setting: {flag}")
        await self.ensure_chat(chat_id)
        await self.conn.execute(f"UPDATE chats SET {flag} = 1 - {flag} WHERE chat_id = ?", (chat_id,))
        await self.conn.commit()

    async def set_chat_number(self, chat_id: int, field: str, value: int) -> None:
        if field not in ("remind_hours", "autodelete_min"):
            raise ValueError(f"Unknown setting: {field}")
        await self._update_chat(chat_id, field, value)

    async def delete_chat(self, chat_id: int) -> None:
        await self.conn.execute("DELETE FROM chats WHERE chat_id = ?", (chat_id,))
        await self.conn.execute("DELETE FROM chat_clans WHERE chat_id = ?", (chat_id,))
        await self.conn.commit()

    async def add_chat_clan(self, chat_id: int, clan_tag: str) -> None:
        """Make a group follow one more clan. Idempotent."""
        await self.conn.execute(
            "INSERT OR IGNORE INTO chat_clans (chat_id, clan_tag) VALUES (?, ?)", (chat_id, clan_tag)
        )
        await self.conn.commit()

    async def add_kicked(self, chat_id: int, tag: str, name: str, reason: str) -> None:
        """Repeating it without a reason keeps the old one."""
        await self.conn.execute(
            """
            INSERT INTO kicked (chat_id, player_tag, player_name, reason, added_at) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (chat_id, player_tag) DO UPDATE SET
                player_name = excluded.player_name,
                reason = CASE WHEN excluded.reason = '' THEN kicked.reason ELSE excluded.reason END,
                added_at = excluded.added_at
            """,
            (chat_id, tag, name, reason, datetime.now(UTC).isoformat()),
        )
        await self.conn.commit()

    async def add_kicked_once(self, chat_id: int, tag: str, name: str, reason: str) -> None:
        """Unlike add_kicked, never touches an existing entry: an admin may have given their own reason."""
        await self.conn.execute(
            "INSERT OR IGNORE INTO kicked (chat_id, player_tag, player_name, reason, added_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (chat_id, tag, name, reason, datetime.now(UTC).isoformat()),
        )
        await self.conn.commit()

    async def remove_kicked(self, chat_id: int, tag: str) -> bool:
        cur = await self.conn.execute(
            "DELETE FROM kicked WHERE chat_id = ? AND player_tag = ?", (chat_id, tag)
        )
        await self.conn.execute(
            "DELETE FROM sent_events WHERE target_id = ? AND war_key = ? AND event = ?", (chat_id, AWAY, tag)
        )
        await self.conn.commit()
        return cur.rowcount > 0

    async def kicked(self, chat_id: int) -> dict[str, Kicked]:
        """By player tag, the latest first."""
        async with self.conn.execute(
            "SELECT player_tag, player_name, reason, added_at FROM kicked WHERE chat_id = ? "
            "ORDER BY added_at DESC",
            (chat_id,),
        ) as cur:
            return {row[0]: Kicked(*row) for row in await cur.fetchall()}

    async def war_players(self, clan_tag: str) -> dict[str, str]:
        """Tag → latest name of everyone who has played a recorded war for the clan."""
        async with self.conn.execute(
            """
            SELECT m.player_tag, m.player_name FROM war_members m JOIN wars w USING (war_key, clan_tag)
            WHERE clan_tag = ? ORDER BY w.ended_at
            """,
            (clan_tag,),
        ) as cur:
            return {row[0]: row[1] for row in await cur.fetchall()}

    async def reserve_clan_tag(self, chat_id: int) -> str | None:
        """The group's extra clan, which the bot calls the reserve (резерв)."""
        async with self.conn.execute(
            "SELECT clan_tag FROM chat_clans WHERE chat_id = ? ORDER BY clan_tag LIMIT 1", (chat_id,)
        ) as cur:
            row = await cur.fetchone()
        return row[0] if row else None

    async def configured_chats(self) -> list[ChatSettings]:
        """One entry per (group, clan). A group with two clans shows up twice,
        with the same settings and a different clan_tag; the notifier groups by clan."""
        async with self.conn.execute("SELECT * FROM chats WHERE clan_tag IS NOT NULL") as cur:
            chats = [ChatSettings.from_row(r) for r in await cur.fetchall()]
        async with self.conn.execute(
            "SELECT c.*, x.clan_tag AS extra_tag FROM chat_clans x JOIN chats c USING (chat_id)"
        ) as cur:
            extras = [
                replace(ChatSettings.from_row(r), clan_tag=r["extra_tag"]) for r in await cur.fetchall()
            ]
        return chats + extras

    async def tracked_clans(self) -> list[str]:
        async with self.conn.execute(
            "SELECT clan_tag FROM chats WHERE clan_tag IS NOT NULL UNION SELECT clan_tag FROM chat_clans"
        ) as cur:
            return [r[0] for r in await cur.fetchall()]

    # --- account links ---

    async def get_link(self, player_tag: str) -> Link | None:
        async with self.conn.execute("SELECT * FROM links WHERE player_tag = ?", (player_tag,)) as cur:
            row = await cur.fetchone()
        return _link(row) if row else None

    async def save_link(self, player_tag: str, telegram_id: int, name: str | None, verified: bool) -> None:
        await self.conn.execute(
            """
            INSERT INTO links (player_tag, telegram_id, player_name, verified)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (player_tag) DO UPDATE SET
                telegram_id = excluded.telegram_id,
                player_name = excluded.player_name,
                verified    = excluded.verified
            """,
            (player_tag, telegram_id, name, int(verified)),
        )
        await self.conn.commit()

    async def delete_link(self, player_tag: str, telegram_id: int, *, even_verified: bool = True) -> bool:
        cur = await self.conn.execute(
            "DELETE FROM links WHERE player_tag = ? AND telegram_id = ? AND (? OR NOT verified)",
            (player_tag, telegram_id, even_verified),
        )
        await self.conn.commit()
        return cur.rowcount > 0

    async def user_links(self, telegram_id: int) -> list[Link]:
        async with self.conn.execute(
            "SELECT * FROM links WHERE telegram_id = ? ORDER BY created_at", (telegram_id,)
        ) as cur:
            return [_link(r) for r in await cur.fetchall()]

    async def links_for_tags(self, tags: list[str]) -> dict[str, Link]:
        if not tags:
            return {}
        placeholders = ",".join("?" * len(tags))
        async with self.conn.execute(
            f"SELECT * FROM links WHERE player_tag IN ({placeholders})", tags
        ) as cur:
            return {r["player_tag"]: _link(r) for r in await cur.fetchall()}

    # --- users ---

    async def mark_user_started(self, telegram_id: int) -> None:
        """The user pressed /start in private chat, so the bot may message them first.

        This also turns reminders back on: they get switched off when a player blocks the bot.
        """
        await self.conn.execute(
            """
            INSERT INTO users (telegram_id, started_bot) VALUES (?, 1)
            ON CONFLICT (telegram_id) DO UPDATE SET started_bot = 1, dm_reminders = 1
            """,
            (telegram_id,),
        )
        await self.conn.commit()

    async def user_started(self, telegram_id: int) -> bool:
        async with self.conn.execute(
            "SELECT started_bot FROM users WHERE telegram_id = ?", (telegram_id,)
        ) as cur:
            row = await cur.fetchone()
        return bool(row and row[0])

    async def set_user_language(self, telegram_id: int, language: str) -> None:
        await self.conn.execute(
            """
            INSERT INTO users (telegram_id, language) VALUES (?, ?)
            ON CONFLICT (telegram_id) DO UPDATE SET language = excluded.language
            """,
            (telegram_id, language),
        )
        await self.conn.commit()

    async def user_language(self, telegram_id: int) -> str | None:
        async with self.conn.execute(
            "SELECT language FROM users WHERE telegram_id = ?", (telegram_id,)
        ) as cur:
            row = await cur.fetchone()
        return row[0] if row else None

    async def set_user_timezone(self, telegram_id: int, timezone: str) -> None:
        await self.conn.execute(
            """
            INSERT INTO users (telegram_id, timezone) VALUES (?, ?)
            ON CONFLICT (telegram_id) DO UPDATE SET timezone = excluded.timezone
            """,
            (telegram_id, timezone),
        )
        await self.conn.commit()

    async def user_timezone(self, telegram_id: int) -> str | None:
        async with self.conn.execute(
            "SELECT timezone FROM users WHERE telegram_id = ?", (telegram_id,)
        ) as cur:
            row = await cur.fetchone()
        return row[0] if row else None

    async def toggle_dm_reminders(self, telegram_id: int) -> bool:
        await self.conn.execute("INSERT OR IGNORE INTO users (telegram_id) VALUES (?)", (telegram_id,))
        await self.conn.execute(
            "UPDATE users SET dm_reminders = 1 - dm_reminders WHERE telegram_id = ?", (telegram_id,)
        )
        await self.conn.commit()
        return await self.dm_reminders_enabled(telegram_id)

    async def disable_dm_reminders(self, telegram_id: int) -> None:
        await self.conn.execute("UPDATE users SET dm_reminders = 0 WHERE telegram_id = ?", (telegram_id,))
        await self.conn.commit()

    async def dm_reminders_enabled(self, telegram_id: int) -> bool:
        async with self.conn.execute(
            "SELECT dm_reminders FROM users WHERE telegram_id = ?", (telegram_id,)
        ) as cur:
            row = await cur.fetchone()
        return bool(row[0]) if row else True

    async def dm_recipients(self, telegram_ids: list[int]) -> dict[int, str | None]:
        """Who can be messaged privately (pressed /start, reminders on) → their language."""
        if not telegram_ids:
            return {}
        placeholders = ",".join("?" * len(telegram_ids))
        async with self.conn.execute(
            f"""SELECT telegram_id, language FROM users
                WHERE started_bot = 1 AND dm_reminders = 1 AND telegram_id IN ({placeholders})""",
            telegram_ids,
        ) as cur:
            return {r[0]: r[1] for r in await cur.fetchall()}

    # --- war history ---

    async def record_war(self, war: War) -> bool:
        """Store a finished war and every member's attacks. Idempotent; True if newly stored."""
        moment = war.end or war.start or war.preparation_start
        ended_at = moment.isoformat() if moment else ""
        cur = await self.conn.execute(
            """
            INSERT OR IGNORE INTO wars (
                war_key, clan_tag, opponent_tag, opponent_name, is_cwl, cwl_season, team_size,
                stars, opponent_stars, destruction, opponent_destruction, result, ended_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                war.key, war.clan.tag, war.opponent.tag, war.opponent.name, int(war.is_cwl),
                war.cwl_season, war.team_size, war.clan.stars, war.opponent.stars,
                war.clan.destruction, war.opponent.destruction, war.result.value, ended_at,
            ),
        )  # fmt: skip
        if cur.rowcount == 0:
            await self.conn.commit()
            return False
        await self.conn.executemany(
            """
            INSERT OR IGNORE INTO war_members (
                war_key, clan_tag, player_tag, player_name, townhall,
                attacks_allowed, attacks_used, stars, triples, destruction
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    war.key,
                    war.clan.tag,
                    m.tag,
                    m.name,
                    m.townhall,
                    war.attacks_per_member,
                    len(m.attacks),
                    war.stars_of(m),
                    sum(1 for a in m.attacks if a.stars == 3),
                    sum(a.destruction for a in m.attacks),
                )  # fmt: skip
                for m in war.clan.members
            ],
        )
        await self.conn.commit()
        return True

    async def save_war_snapshot(self, war: War) -> None:
        """Keep the raw API response of a war. Ended wars are never overwritten."""
        if war.raw is None:
            return
        await self.conn.execute(
            """
            INSERT INTO war_snapshots (war_key, clan_tag, state, fetched_at, body)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (war_key, clan_tag) DO UPDATE SET
                state = excluded.state,
                fetched_at = excluded.fetched_at,
                body = excluded.body
            WHERE war_snapshots.state != 'warEnded'
            """,
            (
                war.key,
                war.clan.tag,
                war.state.value,
                datetime.now(UTC).isoformat(),
                json.dumps(war.raw, ensure_ascii=False),
            ),
        )
        await self.conn.commit()

    async def unfinished_wars(self, clan_tag: str) -> list[War]:
        """Recent wars whose end we haven't seen: as they were on the last successful poll."""
        since = (datetime.now(UTC) - timedelta(days=5)).isoformat()
        async with self.conn.execute(
            """SELECT war_key, body FROM war_snapshots
               WHERE clan_tag = ? AND state != 'warEnded' AND fetched_at > ? AND json_valid(body)""",
            (clan_tag, since),
        ) as cur:
            rows = await cur.fetchall()
        wars = []
        for key, body in rows:
            war_tag = key.removeprefix("cwl:") if key.startswith("cwl:") else None
            war = War.from_api(json.loads(body), is_cwl=bool(war_tag), war_tag=war_tag)
            wars.append(war.oriented(clan_tag))
        return wars

    async def war_snapshot_states(self, war_key: str, clan_tag: str) -> str | None:
        async with self.conn.execute(
            "SELECT state FROM war_snapshots WHERE war_key = ? AND clan_tag = ?", (war_key, clan_tag)
        ) as cur:
            row = await cur.fetchone()
        return row[0] if row else None

    @staticmethod
    def _wars_filter(cwl_season: str | None) -> tuple[str, tuple]:
        if cwl_season:
            return "AND is_cwl = 1 AND cwl_season = ?", (cwl_season,)
        return "", ()

    async def war_record(self, clan_tag: str, limit: int, cwl_season: str | None = None) -> WarRecord:
        extra, params = self._wars_filter(cwl_season)
        async with self.conn.execute(
            f"""
            SELECT result, opponent_name, ended_at FROM wars WHERE clan_tag = ? {extra}
            ORDER BY ended_at DESC LIMIT ?
            """,
            (clan_tag, *params, limit),
        ) as cur:
            rows = await cur.fetchall()
        counts = Counter(row[0] for row in rows)
        opponent, ended_at = (rows[0][1] or "", rows[0][2]) if rows else ("", "")
        return WarRecord(len(rows), counts["win"], counts["lose"], counts["tie"], opponent, ended_at)

    async def clan_player_stats(
        self, clan_tag: str, limit: int, cwl_season: str | None = None
    ) -> list[PlayerStats]:
        """Per-player totals over the clan's last `limit` recorded wars (or one CWL season)."""
        extra, params = self._wars_filter(cwl_season)
        async with self.conn.execute(
            f"""
            WITH recent AS (
                SELECT war_key FROM wars WHERE clan_tag = ? {extra} ORDER BY ended_at DESC LIMIT ?
            )
            SELECT player_tag,
                   (SELECT player_name FROM war_members m2 JOIN wars w2 USING (war_key, clan_tag)
                    WHERE m2.player_tag = m.player_tag ORDER BY w2.ended_at DESC LIMIT 1),
                   COUNT(*), SUM(attacks_used), SUM(attacks_allowed), SUM(stars), SUM(triples),
                   SUM(destruction)
            FROM war_members m
            WHERE clan_tag = ? AND war_key IN (SELECT war_key FROM recent)
            GROUP BY player_tag
            """,
            (clan_tag, *params, limit, clan_tag),
        ) as cur:
            return [PlayerStats(*row) for row in await cur.fetchall()]

    async def war_attacks(self, clan_tag: str, limit: int, cwl_season: str | None = None) -> list[WarAttack]:
        """Every attack in the same wars as clan_player_stats.

        Comes from the raw snapshots; a war without one is skipped.
        """
        extra, params = self._wars_filter(cwl_season)
        async with self.conn.execute(
            f"""
            SELECT body FROM war_snapshots WHERE clan_tag = ? AND war_key IN (
                SELECT war_key FROM wars WHERE clan_tag = ? {extra} ORDER BY ended_at DESC LIMIT ?
            )
            """,
            (clan_tag, clan_tag, *params, limit),
        ) as cur:
            bodies = [row[0] for row in await cur.fetchall()]
        found = []
        for body in bodies:
            war = War.from_api(json.loads(body)).oriented(clan_tag)
            # Members are sorted by map position. Their index is used because in CWL
            # mapPosition counts the whole roster, so it has gaps.
            targets = {m.tag: place for place, m in enumerate(war.opponent.members, start=1)}
            attacks = [(a, m, place) for place, m in enumerate(war.clan.members, start=1) for a in m.attacks]
            best: dict[str, int] = {}  # stars already taken from each base
            made: Counter[str] = Counter()
            for a, m, place in sorted(attacks, key=lambda item: item[0].order):
                made[m.tag] += 1
                if a.defender_tag not in targets:
                    continue
                cleanup = a.stars == 3 and best.get(a.defender_tag, 3) < 3
                best[a.defender_tag] = max(best.get(a.defender_tag, 0), a.stars)
                found.append(
                    WarAttack(
                        m.tag,
                        m.name,
                        place,
                        targets[a.defender_tag],
                        a.stars,
                        a.destruction,
                        cleanup,
                        made[m.tag],
                    )
                )
        return found

    async def war_places(self, clan_tag: str, cwl_season: str | None = None) -> dict[str, int]:
        """Player tag → place on the map of the latest war in war_attacks; empty without its snapshot."""
        extra, params = self._wars_filter(cwl_season)
        async with self.conn.execute(
            f"""
            SELECT body FROM war_snapshots WHERE clan_tag = ? AND war_key = (
                SELECT war_key FROM wars WHERE clan_tag = ? {extra} ORDER BY ended_at DESC LIMIT 1
            )
            """,
            (clan_tag, clan_tag, *params),
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return {}
        war = War.from_api(json.loads(row[0])).oriented(clan_tag)
        return {m.tag: place for place, m in enumerate(war.clan.members, start=1)}

    async def attendance(
        self, clan_tag: str, limit: int, cwl_season: str | None = None
    ) -> list[WarAttendance]:
        """The clan's last `limit` recorded wars (of any kind or of one CWL season), the oldest first."""
        extra, params = self._wars_filter(cwl_season)
        async with self.conn.execute(
            f"""
            WITH recent AS (
                SELECT war_key, clan_tag, ended_at FROM wars WHERE clan_tag = ? {extra}
                ORDER BY ended_at DESC LIMIT ?
            )
            SELECT war_key, ended_at, player_tag, player_name, attacks_allowed, attacks_used
            FROM recent JOIN war_members USING (war_key, clan_tag)
            ORDER BY ended_at, war_key
            """,
            (clan_tag, *params, limit),
        ) as cur:
            rows = await cur.fetchall()
        wars: dict[str, WarAttendance] = {}
        for war_key, ended_at, tag, name, allowed, used in rows:
            war = wars.setdefault(war_key, WarAttendance(ended_at, {}))
            war.members[tag] = (name, allowed, allowed - used)
        return list(wars.values())

    async def player_wars(self, player_tag: str, limit: int) -> list[PlayerWar]:
        async with self.conn.execute(
            """
            SELECT w.opponent_name, w.is_cwl, w.ended_at, m.attacks_used, m.attacks_allowed,
                   m.stars, m.triples, m.destruction
            FROM war_members m JOIN wars w USING (war_key, clan_tag)
            WHERE m.player_tag = ?
            ORDER BY w.ended_at DESC LIMIT ?
            """,
            (player_tag, limit),
        ) as cur:
            return [PlayerWar(r[0], bool(r[1]), *r[2:]) for r in await cur.fetchall()]

    async def player_name(self, player_tag: str) -> str | None:
        async with self.conn.execute(
            """
            SELECT m.player_name FROM war_members m JOIN wars w USING (war_key, clan_tag)
            WHERE m.player_tag = ? ORDER BY w.ended_at DESC LIMIT 1
            """,
            (player_tag,),
        ) as cur:
            row = await cur.fetchone()
        return row[0] if row else None

    async def latest_cwl_season(self, clan_tag: str) -> str | None:
        async with self.conn.execute(
            "SELECT MAX(cwl_season) FROM wars WHERE clan_tag = ? AND is_cwl = 1", (clan_tag,)
        ) as cur:
            row = await cur.fetchone()
        return row[0] if row else None

    # --- notification journal ---

    async def sent_events(self, target_id: int, war_key: str) -> set[str]:
        async with self.conn.execute(
            "SELECT event FROM sent_events WHERE target_id = ? AND war_key = ?", (target_id, war_key)
        ) as cur:
            return {r[0] for r in await cur.fetchall()}

    async def mark_sent(self, target_id: int, war_key: str, event: str) -> None:
        await self.conn.execute(
            "INSERT OR IGNORE INTO sent_events (target_id, war_key, event) VALUES (?, ?, ?)",
            (target_id, war_key, event),
        )
        await self.conn.commit()

    async def unmark_sent(self, target_id: int, war_key: str, event: str) -> None:
        await self.conn.execute(
            "DELETE FROM sent_events WHERE target_id = ? AND war_key = ? AND event = ?",
            (target_id, war_key, event),
        )
        await self.conn.commit()

    async def prune_sent_events(self, days: int = 30) -> None:
        await self.conn.execute(
            "DELETE FROM sent_events WHERE sent_at < datetime('now', ?) AND war_key NOT IN (?, ?, ?)",
            (f"-{days} days", LEFT, AWAY, ROLLCALL),
        )
        await self.conn.commit()


def _link(row: aiosqlite.Row) -> Link:
    return Link(
        player_tag=row["player_tag"],
        telegram_id=row["telegram_id"],
        player_name=row["player_name"],
        verified=bool(row["verified"]),
    )
