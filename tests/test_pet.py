"""The pet's rules: decay, actions, growing up, dying, saving."""

import json
import random

import pytest

from aula_pet.pet import Pet

HOUR = 3600.0


@pytest.fixture(autouse=True)
def _fixed_random():
    """Sickness and pooping are random; pin the seed so tests are stable."""
    random.seed(1234)


def test_hatch_starts_healthy():
    pet = Pet.hatch("CED", now=0)
    assert pet.name == "CED"
    assert pet.alive and not pet.sick and pet.poops == 0
    assert pet.stage == "EGG"


def test_name_is_upper_and_trimmed():
    assert Pet.hatch("a-very-long-pet-name", now=0).name == "A-VERY-LON"


def test_stats_decay_over_time():
    pet = Pet.hatch(now=0)
    pet.tick(now=HOUR)
    assert pet.fullness == pytest.approx(80 - 60 * 0.60, abs=0.01)
    assert pet.happiness == pytest.approx(80 - 60 * 0.40, abs=0.01)


def test_stats_never_go_negative():
    pet = Pet.hatch(now=0)
    pet.tick(now=HOUR * 12)
    assert pet.fullness == 0
    assert pet.happiness == 0


def test_time_only_moves_forward():
    pet = Pet.hatch(now=HOUR)
    pet.tick(now=0)
    assert pet.fullness == 80
    assert pet.last_tick == HOUR


def test_catchup_can_be_capped():
    capped = Pet.hatch(now=0)
    capped.tick(now=HOUR * 10, max_catchup_minutes=30)
    uncapped = Pet.hatch(now=0)
    uncapped.tick(now=HOUR * 10)
    assert capped.fullness > uncapped.fullness


def test_pet_grows_up():
    stages = []
    for hours in (0, 1, 3, 13, 60):
        pet = Pet.hatch(now=0)
        pet.last_tick = hours * HOUR       # age without the neglect
        stages.append(pet.stage)
    assert stages == ["EGG", "BABY", "CHILD", "TEEN", "ADULT"]


def test_feeding_fills_the_pet_up():
    pet = Pet.hatch(now=0)
    pet.fullness = 40
    pet.feed("meal", now=0)
    assert pet.fullness == 70
    assert pet.weight == 11


def test_overfeeding_is_refused_and_hurts():
    pet = Pet.hatch(now=0)
    pet.fullness = 98
    message = pet.feed("meal", now=0)
    assert "stuffed" in message
    assert pet.health < 100


def test_unknown_food_is_rejected():
    with pytest.raises(ValueError):
        Pet.hatch(now=0).feed("pizza", now=0)


def test_playing_costs_energy_and_food():
    pet = Pet.hatch(now=0)
    pet.play(now=0)
    assert pet.happiness == 98
    assert pet.energy == 82
    assert pet.fullness == 75


def test_too_tired_to_play():
    pet = Pet.hatch(now=0)
    pet.energy = 5
    pet.play(now=0)
    assert pet.energy == 5


def test_cleaning_clears_the_mess():
    pet = Pet.hatch(now=0)
    pet.poops, pet.hygiene = 3, 20
    assert "3" in pet.clean(now=0)
    assert pet.poops == 0 and pet.hygiene == 100


def test_medicine_only_helps_when_sick():
    pet = Pet.hatch(now=0)
    pet.sick, pet.health = True, 50
    pet.heal(now=0)
    assert not pet.sick and pet.health == 70

    grumpy = Pet.hatch(now=0)
    before = grumpy.happiness
    grumpy.heal(now=0)
    assert grumpy.happiness < before


def test_sleep_restores_energy_without_starving_as_fast():
    pet = Pet.hatch(now=0)
    pet.energy = 10
    pet.put_to_sleep(now=0)
    pet.tick(now=HOUR)
    assert pet.energy > 90
    # Sleeping burns food more slowly than being awake.
    assert pet.fullness > 80 - 60 * 0.60


def test_waking_an_exhausted_pet_is_a_care_mistake():
    pet = Pet.hatch(now=0)
    pet.energy = 20
    pet.put_to_sleep(now=0)
    pet.wake(now=0)
    assert pet.care_mistakes == 1


def test_pet_falls_asleep_when_out_of_energy():
    pet = Pet.hatch(now=0)
    pet.energy = 1
    pet.tick(now=600)
    assert pet.asleep


def test_total_neglect_is_fatal_but_not_overnight():
    survivor = Pet.hatch(now=0)
    survivor.tick(now=HOUR * 12)
    assert survivor.alive

    goner = Pet.hatch(now=0)
    goner.tick(now=HOUR * 48)
    assert not goner.alive and goner.death_cause


def test_death_is_recorded_at_the_moment_it_happened():
    pet = Pet.hatch(now=0)
    pet.tick(now=HOUR * 72)
    assert 0 < pet.died_at < HOUR * 72
    # Age stops at death rather than continuing to climb.
    assert pet.age_minutes(now=HOUR * 500) == pytest.approx(pet.died_at / 60)


def test_a_dead_pet_does_not_change():
    pet = Pet.hatch(now=0)
    pet.tick(now=HOUR * 48)
    before = pet.to_dict()
    pet.tick(now=HOUR * 96)
    after = pet.to_dict()
    for key in ("health", "fullness", "poops", "alive"):
        assert before[key] == after[key]
    assert "gone" in pet.feed(now=HOUR * 96)


def test_a_cared_for_pet_stays_healthy():
    pet = Pet.hatch(now=0)
    now = 0.0
    for _ in range(48):                       # two days, tended every hour
        now += HOUR
        pet.tick(now=now)
        pet.feed("meal", now=now)
        pet.play(now=now)
        pet.clean(now=now)
        if pet.sick:
            pet.heal(now=now)
    assert pet.alive
    assert pet.health > 80
    assert pet.stage == "ADULT"


def test_mood_reflects_state():
    pet = Pet.hatch(now=0)
    pet.happiness, pet.fullness = 90, 90
    assert pet.mood == "HAPPY"
    pet.sick = True
    assert pet.mood == "SICK"
    pet.asleep = True
    assert pet.mood == "SLEEP"
    pet.alive = False
    assert pet.mood == "DEAD"


def test_needs_are_ordered_by_urgency():
    pet = Pet.hatch(now=0)
    pet.fullness, pet.happiness, pet.sick = 25, 10, True
    assert pet.needs[0] == "MEDICINE"
    assert pet.needs.index("PLAY") < pet.needs.index("FOOD")


def test_save_and_load_round_trip(tmp_path):
    pet = Pet.hatch("ROUND", now=1000)
    pet.tick(now=1000 + HOUR)
    path = tmp_path / "nested" / "pet.json"
    pet.save(path)

    loaded = Pet.load(path)
    assert loaded.to_dict() == pet.to_dict()


def test_corrupt_save_does_not_crash(tmp_path):
    path = tmp_path / "pet.json"
    path.write_text("{ this is not json")
    assert Pet.load(path) is None
    assert Pet.load_or_hatch(path, "FRESH").name == "FRESH"


def test_unknown_fields_in_a_save_are_ignored(tmp_path):
    path = tmp_path / "pet.json"
    pet = Pet.hatch("OLD", now=0)
    data = pet.to_dict()
    data["some_future_field"] = 42
    path.write_text(json.dumps(data))
    assert Pet.load(path).name == "OLD"
