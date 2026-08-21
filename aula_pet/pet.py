"""The pet itself: its stats, the rules that age it, and JSON persistence.

The pet ages in real time. Every stat is stored alongside the timestamp of the
last simulated minute, so closing the program doesn't pause the pet -- exactly
like the keychain toys this is copying. Come back after a nap and it's hungry;
come back after a week and you're holding a funeral.
"""

from __future__ import annotations

import json
import os
import random
import tempfile
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path

STATE_VERSION = 1

MAX_STAT = 100.0

#: Stats drain per minute of real time while the pet is awake.
DECAY_PER_MIN = {
    "fullness": 0.60,   # empty in ~2h45m from full
    "happiness": 0.40,  # bored in ~4h
    "energy": 0.35,     # sleepy in ~4h45m
    "hygiene": 0.20,    # grubby in ~8h, faster with poop on the floor
}

#: Stats recover per minute while asleep.
SLEEP_RECOVERY = {"energy": 2.5, "health": 0.15}

STAGES = (
    # (stage name, age in minutes at which the pet reaches it)
    ("EGG", 0),
    ("BABY", 3),
    ("CHILD", 2 * 60),
    ("TEEN", 12 * 60),
    ("ADULT", 48 * 60),
)

MEALS = {
    # name: (fullness, happiness, weight)
    "meal": (30.0, 2.0, 1.0),
    "snack": (10.0, 12.0, 1.5),
}


def default_state_path() -> Path:
    """Where the pet lives when no explicit path is given."""
    root = os.environ.get("AULA_PET_HOME")
    if root:
        return Path(root).expanduser() / "pet.json"
    return Path.home() / ".aula_pet" / "pet.json"


def _clamp(value: float, low: float = 0.0, high: float = MAX_STAT) -> float:
    return max(low, min(high, value))


@dataclass
class Pet:
    """Everything that makes up one pet. Plain data, JSON round-trippable."""

    name: str = "BLOB"
    born_at: float = 0.0
    last_tick: float = 0.0

    fullness: float = 80.0
    happiness: float = 80.0
    energy: float = 90.0
    hygiene: float = 100.0
    health: float = 100.0

    weight: float = 10.0
    asleep: bool = False
    sick: bool = False
    poops: int = 0
    alive: bool = True
    death_cause: str = ""
    died_at: float = 0.0

    care_mistakes: int = 0
    next_poop_at: float = 0.0

    # Transient bubble of text shown on screen after an action ("YUM!").
    note: str = ""
    note_until: float = 0.0

    # Internal edge-detectors so one long neglect isn't counted every minute.
    _hunger_alarm: bool = field(default=False, repr=False)
    _fun_alarm: bool = field(default=False, repr=False)

    # ---------------------------------------------------------------- birth

    @classmethod
    def hatch(cls, name: str = "BLOB", now: float | None = None) -> "Pet":
        now = time.time() if now is None else now
        return cls(name=name.upper()[:10], born_at=now, last_tick=now,
                   next_poop_at=now + random.uniform(900, 1800))

    # ------------------------------------------------------------ properties

    def age_minutes(self, now: float | None = None) -> float:
        # The pet's own clock is `last_tick`, not the wall clock -- everything
        # that reads age (stage, status bar) then agrees with the last frame.
        now = self.last_tick if now is None else now
        end = self.died_at if not self.alive and self.died_at else now
        return max(0.0, (end - self.born_at) / 60.0)

    @property
    def stage(self) -> str:
        age = self.age_minutes()
        current = STAGES[0][0]
        for name, at in STAGES:
            if age >= at:
                current = name
        return current

    def age_text(self, now: float | None = None) -> str:
        """Compact age for the status bar: 4M, 3H, 2D."""
        minutes = self.age_minutes(now)
        if minutes < 60:
            return f"{int(minutes)}M"
        if minutes < 60 * 48:
            return f"{int(minutes // 60)}H"
        return f"{int(minutes // 1440)}D"

    @property
    def mood(self) -> str:
        """One word for how the pet should be drawn."""
        if not self.alive:
            return "DEAD"
        if self.asleep:
            return "SLEEP"
        if self.sick:
            return "SICK"
        if self.fullness <= 20 or self.happiness <= 20 or self.hygiene <= 15:
            return "SAD"
        if self.happiness >= 75 and self.fullness >= 50:
            return "HAPPY"
        return "OK"

    @property
    def needs(self) -> list[str]:
        """Short list of what the pet wants right now, most urgent first."""
        wants: list[tuple[float, str]] = []
        if not self.alive:
            return []
        if self.sick:
            wants.append((-1, "MEDICINE"))
        if self.poops:
            wants.append((5, "CLEANING"))
        if self.fullness < 30:
            wants.append((self.fullness, "FOOD"))
        if self.happiness < 30:
            wants.append((self.happiness, "PLAY"))
        if self.energy < 20 and not self.asleep:
            wants.append((self.energy, "SLEEP"))
        if self.hygiene < 30:
            wants.append((self.hygiene, "A BATH"))
        return [w for _, w in sorted(wants)]

    # ---------------------------------------------------------------- ticking

    def tick(self, now: float | None = None, max_catchup_minutes: float | None = None) -> "Pet":
        """Advance the simulation up to `now`, one minute at a time.

        Minute-sized steps keep the random events (pooping, falling ill) at a
        sane rate whether the program ran continuously or was closed for a day.
        """
        now = time.time() if now is None else now
        if now <= self.last_tick:
            self.last_tick = max(self.last_tick, now)
            return self

        minutes = (now - self.last_tick) / 60.0
        if max_catchup_minutes is not None:
            minutes = min(minutes, max_catchup_minutes)

        if not self.alive:
            self.last_tick = now
            return self

        whole, remainder = divmod(minutes, 1.0)
        for _ in range(int(whole)):
            self.last_tick += 60.0
            self._step(1.0)
            if not self.alive:
                break
        if self.alive and remainder:
            self.last_tick += remainder * 60.0
            self._step(remainder)

        self.last_tick = now
        self._maybe_poop(now)
        if self.note and now >= self.note_until:
            self.note = ""
        return self

    def _step(self, minutes: float) -> None:
        """Simulate `minutes` (<= 1) of pet life."""
        if self.asleep:
            self.energy = _clamp(self.energy + SLEEP_RECOVERY["energy"] * minutes)
            self.fullness = _clamp(self.fullness - DECAY_PER_MIN["fullness"] * 0.4 * minutes)
            self.happiness = _clamp(self.happiness - DECAY_PER_MIN["happiness"] * 0.2 * minutes)
            if self.energy >= 99:
                self.asleep = False
                self.note, self.note_until = "GOOD MORNING", self.last_tick + 5
        else:
            for stat, rate in DECAY_PER_MIN.items():
                setattr(self, stat, _clamp(getattr(self, stat) - rate * minutes))
            # Poop on the floor makes the mess pile up faster.
            self.hygiene = _clamp(self.hygiene - 0.5 * self.poops * minutes)
            if self.energy <= 0:
                self.asleep = True
                self.note, self.note_until = "ZZZ...", self.last_tick + 5

        self._roll_sickness(minutes)
        self._apply_health(minutes)
        self._count_care_mistakes()

    def _roll_sickness(self, minutes: float) -> None:
        if self.sick:
            return
        chance = 0.002
        if self.poops >= 2:
            chance += 0.020
        if self.hygiene <= 10:
            chance += 0.020
        if self.fullness <= 0:
            chance += 0.030
        if self.weight >= 45:
            chance += 0.010
        if random.random() < chance * minutes:
            self.sick = True
            self.note, self.note_until = "FEELS BAD", self.last_tick + 8

    def _apply_health(self, minutes: float) -> None:
        # Tuned so a pet that is ignored completely lasts the best part of a
        # day: long enough to survive a night's sleep, short enough that
        # walking away for a weekend has consequences.
        drain = 0.0
        if self.fullness <= 0:
            drain += 0.035
        if self.sick:
            drain += 0.035
        if self.hygiene <= 0:
            drain += 0.020
        if self.happiness <= 0:
            drain += 0.015

        if drain:
            self.health = _clamp(self.health - drain * minutes)
        elif self.asleep:
            self.health = _clamp(self.health + SLEEP_RECOVERY["health"] * minutes)
        elif min(self.fullness, self.happiness, self.hygiene) > 50:
            self.health = _clamp(self.health + 0.08 * minutes)

        if self.health <= 0:
            self._die()

    def _die(self) -> None:
        self.alive = False
        self.died_at = self.last_tick
        self.health = 0.0
        if self.sick:
            self.death_cause = "UNTREATED ILLNESS"
        elif self.fullness <= 0:
            self.death_cause = "HUNGER"
        elif self.hygiene <= 0:
            self.death_cause = "NEGLECT"
        else:
            self.death_cause = "A SAD LITTLE LIFE"
        self.note, self.note_until = "R.I.P.", self.last_tick + 3600

    def _count_care_mistakes(self) -> None:
        """One neglected need counts once, not once per simulated minute."""
        if self.fullness <= 0 and not self._hunger_alarm:
            self._hunger_alarm, self.care_mistakes = True, self.care_mistakes + 1
        elif self.fullness > 30:
            self._hunger_alarm = False

        if self.happiness <= 0 and not self._fun_alarm:
            self._fun_alarm, self.care_mistakes = True, self.care_mistakes + 1
        elif self.happiness > 30:
            self._fun_alarm = False

    def _maybe_poop(self, now: float) -> None:
        while self.next_poop_at and now >= self.next_poop_at and self.poops < 4:
            self.poops += 1
            self.next_poop_at = now + random.uniform(1200, 2400)
        if self.poops >= 4:
            self.next_poop_at = now + random.uniform(1200, 2400)

    # ---------------------------------------------------------------- actions

    def _act(self, note: str, now: float, seconds: float = 4.0) -> None:
        self.note, self.note_until = note, now + seconds

    def feed(self, kind: str = "meal", now: float | None = None) -> str:
        now = time.time() if now is None else now
        if not self.alive:
            return "Your pet is gone."
        if self.asleep:
            return f"{self.name} is asleep. Wake it first."
        if kind not in MEALS:
            raise ValueError(f"unknown food {kind!r}; try {'/'.join(MEALS)}")

        fullness, happiness, weight = MEALS[kind]
        if self.fullness >= 95:
            self.health = _clamp(self.health - 3)
            self.happiness = _clamp(self.happiness - 5)
            self.weight += weight
            self._act("TOO FULL!", now)
            return f"{self.name} is stuffed and refuses to eat more."

        self.fullness = _clamp(self.fullness + fullness)
        self.happiness = _clamp(self.happiness + happiness)
        self.weight += weight
        if not self.next_poop_at or self.next_poop_at > now + 2400:
            self.next_poop_at = now + random.uniform(900, 1800)
        self._act("YUM!", now)
        return f"{self.name} ate the {kind}."

    def play(self, now: float | None = None) -> str:
        now = time.time() if now is None else now
        if not self.alive:
            return "Your pet is gone."
        if self.asleep:
            return f"{self.name} is asleep."
        if self.energy < 10:
            self.happiness = _clamp(self.happiness - 2)
            self._act("TOO TIRED", now)
            return f"{self.name} is too tired to play."

        self.happiness = _clamp(self.happiness + 18)
        self.energy = _clamp(self.energy - 8)
        self.fullness = _clamp(self.fullness - 5)
        self.weight = max(1.0, self.weight - 1.0)
        self._act("FUN!", now)
        return f"You played with {self.name}."

    def clean(self, now: float | None = None) -> str:
        now = time.time() if now is None else now
        if not self.alive:
            return "Your pet is gone."
        had = self.poops
        self.poops = 0
        self.hygiene = MAX_STAT
        self.happiness = _clamp(self.happiness + 3)
        self._act("SO FRESH", now)
        return f"Cleaned up {had} mess{'es' if had != 1 else ''}." if had else "All tidy already."

    def heal(self, now: float | None = None) -> str:
        now = time.time() if now is None else now
        if not self.alive:
            return "Your pet is gone."
        if not self.sick:
            self.happiness = _clamp(self.happiness - 4)
            self._act("BLEH", now)
            return f"{self.name} isn't sick and hates the taste."
        self.sick = False
        self.health = _clamp(self.health + 20)
        self._act("MUCH BETTER", now)
        return f"{self.name} took its medicine."

    def put_to_sleep(self, now: float | None = None) -> str:
        now = time.time() if now is None else now
        if not self.alive:
            return "Your pet is gone."
        if self.asleep:
            return f"{self.name} is already asleep."
        self.asleep = True
        self._act("ZZZ...", now, 8)
        return f"Lights out for {self.name}."

    def wake(self, now: float | None = None) -> str:
        now = time.time() if now is None else now
        if not self.alive:
            return "Your pet is gone."
        if not self.asleep:
            return f"{self.name} is already awake."
        self.asleep = False
        if self.energy < 60:
            self.happiness = _clamp(self.happiness - 10)
            self.care_mistakes += 1
            self._act("HEY!", now)
            return f"{self.name} did not want to get up."
        self._act("MORNING!", now)
        return f"{self.name} woke up."

    def pat(self, now: float | None = None) -> str:
        now = time.time() if now is None else now
        if not self.alive:
            return "Your pet is gone."
        if self.asleep:
            return f"{self.name} snuffles in its sleep."
        self.happiness = _clamp(self.happiness + 6)
        self._act("<3", now)
        return f"{self.name} leans into it."

    # ------------------------------------------------------------ persistence

    def to_dict(self) -> dict:
        data = asdict(self)
        data["version"] = STATE_VERSION
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Pet":
        fields = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in fields})

    def save(self, path: Path) -> None:
        """Write atomically so a crash mid-write can't corrupt the save."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(handle, "w") as fh:
                json.dump(self.to_dict(), fh, indent=2)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    @classmethod
    def load(cls, path: Path) -> "Pet | None":
        path = Path(path)
        if not path.exists():
            return None
        try:
            return cls.from_dict(json.loads(path.read_text()))
        except (json.JSONDecodeError, TypeError, ValueError):
            return None

    @classmethod
    def load_or_hatch(cls, path: Path, name: str = "BLOB") -> "Pet":
        return cls.load(path) or cls.hatch(name)
