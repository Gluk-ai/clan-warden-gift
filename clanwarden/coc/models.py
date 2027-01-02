"""Clash of Clans API data models.

Raw JSON responses are turned into dataclasses at the boundary. The rest of
the code works with typed objects and never has to guess whether a dict has
an "attacks" key and whether it's a list.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum


class WarState(StrEnum):
    NOT_IN_WAR = "notInWar"
    PREPARATION = "preparation"
    IN_WAR = "inWar"
    ENDED = "warEnded"

    @classmethod
    def parse(cls, raw: str | None) -> WarState:
        try:
            return cls(raw)
        except ValueError:
            return cls.NOT_IN_WAR

    @property
    def is_active(self) -> bool:
        return self in (WarState.PREPARATION, WarState.IN_WAR)


class WarResult(StrEnum):
    WIN = "win"
    LOSE = "lose"
    TIE = "tie"


def parse_time(raw: str | None) -> datetime | None:
    """'20240131T120000.000Z' -> datetime in UTC."""
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y%m%dT%H%M%S.%fZ").replace(tzinfo=UTC)
    except ValueError:
        try:
            return datetime.strptime(raw, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        except ValueError:
            return None


@dataclass(frozen=True)
class Attack:
    attacker_tag: str
    defender_tag: str
    stars: int
    destruction: float
    order: int

    @classmethod
    def from_api(cls, data: dict) -> Attack:
        return cls(
            attacker_tag=data.get("attackerTag", ""),
            defender_tag=data.get("defenderTag", ""),
            stars=int(data.get("stars", 0)),
            destruction=float(data.get("destructionPercentage", 0)),
            order=int(data.get("order", 0)),
        )


@dataclass(frozen=True)
class WarMember:
    tag: str
    name: str
    map_position: int
    townhall: int
    attacks: tuple[Attack, ...] = ()

    @classmethod
    def from_api(cls, data: dict) -> WarMember:
        attacks = data.get("attacks") or []
        return cls(
            tag=data.get("tag", ""),
            name=data.get("name", "?"),
            map_position=int(data.get("mapPosition", 0)),
            townhall=int(data.get("townhallLevel", 0)),
            attacks=tuple(sorted((Attack.from_api(a) for a in attacks), key=lambda a: a.order)),
        )


@dataclass(frozen=True)
class Target:
    place: int
    member: WarMember
    stars: int | None  # None: nobody has attacked it yet
    destruction: float


@dataclass(frozen=True)
class WarClan:
    tag: str
    name: str
    stars: int
    destruction: float
    attacks_used: int
    members: tuple[WarMember, ...] = ()

    @classmethod
    def from_api(cls, data: dict | None) -> WarClan:
        data = data or {}
        members = sorted(
            (WarMember.from_api(m) for m in data.get("members") or []),
            key=lambda m: m.map_position,
        )
        return cls(
            tag=data.get("tag", ""),
            name=data.get("name", "?"),
            stars=int(data.get("stars", 0)),
            destruction=float(data.get("destructionPercentage", 0)),
            attacks_used=int(data.get("attacks", 0)),
            members=tuple(members),
        )


@dataclass(frozen=True)
class War:
    state: WarState
    team_size: int
    attacks_per_member: int
    preparation_start: datetime | None
    start: datetime | None
    end: datetime | None
    clan: WarClan
    opponent: WarClan
    is_cwl: bool = False
    war_tag: str | None = None
    cwl_season: str | None = None
    # The API response as received. Kept so every poll can be saved verbatim:
    # the detailed attacks are only available while the war is live.
    raw: dict | None = field(default=None, compare=False, repr=False)

    @classmethod
    def from_api(cls, data: dict, *, is_cwl: bool = False, war_tag: str | None = None) -> War:
        # In CWL every player has one attack, and the API doesn't always send the field.
        default_attacks = 1 if is_cwl else 2
        return cls(
            state=WarState.parse(data.get("state")),
            team_size=int(data.get("teamSize", 0)),
            attacks_per_member=int(data.get("attacksPerMember") or default_attacks),
            preparation_start=parse_time(data.get("preparationStartTime")),
            start=parse_time(data.get("startTime")),
            end=parse_time(data.get("endTime")),
            clan=WarClan.from_api(data.get("clan")),
            opponent=WarClan.from_api(data.get("opponent")),
            is_cwl=is_cwl,
            war_tag=war_tag,
            raw=data,
        )

    # --- derived values ---

    @property
    def key(self) -> str:
        """A stable war identifier — the notification journal is keyed by it.

        Clan tags are sorted so the key doesn't depend on which side we look
        from. The preparation start time tells apart two wars against the same
        opponent.
        """
        if self.war_tag:
            return f"cwl:{self.war_tag}"
        a, b = sorted((self.clan.tag, self.opponent.tag))
        prep = self.preparation_start.strftime("%Y%m%dT%H%M%S") if self.preparation_start else "?"
        return f"war:{a}:{b}:{prep}"

    @property
    def total_attacks(self) -> int:
        return self.team_size * self.attacks_per_member

    def involves(self, clan_tag: str) -> bool:
        return clan_tag in (self.clan.tag, self.opponent.tag)

    def oriented(self, our_tag: str) -> War:
        """Return the war with our clan in `clan`.

        CWL wars aren't tied to a side: our clan may be in `clan` or in `opponent`.
        """
        if self.opponent.tag == our_tag:
            return replace(self, clan=self.opponent, opponent=self.clan)
        return self

    def attacks_left(self, member: WarMember) -> int:
        return max(self.attacks_per_member - len(member.attacks), 0)

    def stars_of(self, member: WarMember) -> int:
        return sum(a.stars for a in member.attacks)

    def members_with_attacks_left(self) -> list[WarMember]:
        return [m for m in self.clan.members if self.attacks_left(m) > 0]

    def open_targets(self) -> list[Target]:
        """Enemy bases nobody has taken three stars from, in the order of the map."""
        best: dict[str, tuple[int, float]] = {}
        for attack in (a for m in self.clan.members for a in m.attacks):
            result = (attack.stars, attack.destruction)
            best[attack.defender_tag] = max(best.get(attack.defender_tag, result), result)
        # The index, not map_position: in CWL the latter counts the whole roster, so it has gaps.
        targets = [
            Target(place, m, *best.get(m.tag, (None, 0.0)))
            for place, m in enumerate(self.opponent.members, start=1)
        ]
        return [target for target in targets if target.stars != 3]

    @property
    def result(self) -> WarResult:
        """Result for our clan: more stars wins; on equal stars, higher destruction."""
        ours = (self.clan.stars, self.clan.destruction)
        theirs = (self.opponent.stars, self.opponent.destruction)
        if ours > theirs:
            return WarResult.WIN
        if ours < theirs:
            return WarResult.LOSE
        return WarResult.TIE


@dataclass(frozen=True)
class CwlClan:
    tag: str
    name: str
    level: int


@dataclass(frozen=True)
class CwlGroup:
    state: str  # preparation / inWar / ended
    season: str
    clans: tuple[CwlClan, ...]
    rounds: tuple[tuple[str, ...], ...]  # warTags per round; "#0" means the round isn't drawn yet

    @classmethod
    def from_api(cls, data: dict) -> CwlGroup:
        return cls(
            state=data.get("state", "ended"),
            season=data.get("season", ""),
            clans=tuple(
                CwlClan(tag=c.get("tag", ""), name=c.get("name", "?"), level=int(c.get("clanLevel", 0)))
                for c in data.get("clans") or []
            ),
            rounds=tuple(
                tuple(t for t in r.get("warTags") or [] if t and t != "#0") for r in data.get("rounds") or []
            ),
        )

    @property
    def is_active(self) -> bool:
        return self.state in ("preparation", "inWar")

    def clan_name(self, tag: str) -> str:
        return next((c.name for c in self.clans if c.tag == tag), tag)


@dataclass
class CwlStanding:
    tag: str
    name: str
    stars: int = 0
    destruction: float = 0.0
    wins: int = 0
    wars_played: int = 0


@dataclass(frozen=True)
class PlayerClan:
    tag: str
    name: str


@dataclass(frozen=True)
class Player:
    tag: str
    name: str
    townhall: int
    clan: PlayerClan | None = None

    @classmethod
    def from_api(cls, data: dict) -> Player:
        clan = data.get("clan")
        return cls(
            tag=data.get("tag", ""),
            name=data.get("name", "?"),
            townhall=int(data.get("townHallLevel", 0)),
            clan=PlayerClan(tag=clan.get("tag", ""), name=clan.get("name", "?")) if clan else None,
        )


@dataclass(frozen=True)
class ClanMember:
    tag: str
    name: str
    role: str


@dataclass(frozen=True)
class Clan:
    tag: str
    name: str
    level: int
    war_log_public: bool
    members: tuple[ClanMember, ...] = field(default_factory=tuple)

    @classmethod
    def from_api(cls, data: dict) -> Clan:
        return cls(
            tag=data.get("tag", ""),
            name=data.get("name", "?"),
            level=int(data.get("clanLevel", 0)),
            war_log_public=bool(data.get("isWarLogPublic", False)),
            members=tuple(
                ClanMember(tag=m.get("tag", ""), name=m.get("name", "?"), role=m.get("role", "member"))
                for m in data.get("memberList") or []
            ),
        )


RAID_ATTACKS = 5  # one more is earned by finishing a district


@dataclass(frozen=True)
class RaidMember:
    tag: str
    name: str
    attacks: int
    limit: int
    looted: int

    @property
    def left(self) -> int:
        return max(self.limit - self.attacks, 0)


@dataclass(frozen=True)
class RaidWeekend:
    """A Clan Capital raid weekend. The API lists only the players who have attacked."""

    ongoing: bool
    start: datetime | None
    end: datetime | None
    looted: int
    members: tuple[RaidMember, ...] = ()

    @classmethod
    def from_api(cls, data: dict) -> RaidWeekend:
        return cls(
            ongoing=data.get("state") == "ongoing",
            start=parse_time(data.get("startTime")),
            end=parse_time(data.get("endTime")),
            looted=int(data.get("capitalTotalLoot") or 0),
            members=tuple(
                RaidMember(
                    tag=m.get("tag", ""),
                    name=m.get("name", "?"),
                    attacks=int(m.get("attacks") or 0),
                    limit=int(m.get("attackLimit") or RAID_ATTACKS) + int(m.get("bonusAttackLimit") or 0),
                    looted=int(m.get("capitalResourcesLooted") or 0),
                )
                for m in data.get("members") or []
            ),
        )

    def with_clan(self, clan: Clan, elsewhere: Collection[str] = ()) -> list[RaidMember]:
        """Everyone in the clan now, with attacks made or not. Without those who have raided in
        another clan: the game lets a player raid for one clan per weekend."""
        made = {m.tag: m for m in self.members}
        return [
            made.get(m.tag) or RaidMember(m.tag, m.name, 0, RAID_ATTACKS, 0)
            for m in clan.members
            if m.tag in made or m.tag not in elsewhere
        ]
