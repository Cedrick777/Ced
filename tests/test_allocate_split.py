"""Fixed-amount allocation: one person's share typed in, the rest share
whatever is left."""
import pytest

from expense_splitter.splitting import allocate_split, unallocated


def test_one_fixed_amount_rest_split_the_remainder():
    # 500 bill, Ced pinned at 165 -> Cy and Erik share the other 335
    split = allocate_split(500.0, ["Ced", "Cy", "Erik"], {"Ced": 165.0})

    assert split == {"Ced": 165.0, "Cy": 167.50, "Erik": 167.50}
    assert unallocated(500.0, split) == 0.0


def test_two_fixed_amounts_leave_the_rest_to_the_last_person():
    split = allocate_split(500.0, ["Ced", "Cy", "Erik"], {"Ced": 165.0, "Cy": 170.0})

    assert split["Erik"] == 165.0
    assert unallocated(500.0, split) == 0.0


def test_no_fixed_amounts_is_a_plain_even_split():
    split = allocate_split(500.0, ["Ced", "Cy", "Erik"], {})

    assert round(sum(split.values()), 2) == 500.0
    assert sorted(split.values()) == [166.66, 166.67, 166.67]


def test_uneven_remainder_still_foots_exactly():
    split = allocate_split(100.0, ["A", "B", "C"], {"A": 0.01})

    assert round(sum(split.values()), 2) == 100.0


def test_single_person_takes_the_whole_amount():
    assert allocate_split(500.0, ["Ced"], {}) == {"Ced": 500.0}


def test_everyone_fixed_leaves_the_shortfall_visible():
    split = allocate_split(500.0, ["Ced", "Cy"], {"Ced": 165.0, "Cy": 170.0})

    assert split == {"Ced": 165.0, "Cy": 170.0}
    assert unallocated(500.0, split) == 165.0


def test_fixed_amounts_over_the_total_push_the_rest_negative():
    split = allocate_split(500.0, ["Ced", "Cy"], {"Ced": 600.0})

    assert split["Cy"] == -100.0
    assert unallocated(500.0, split) == 0.0


def test_fixed_entry_for_an_unselected_person_is_ignored():
    split = allocate_split(500.0, ["Cy"], {"Ced": 165.0})

    assert split == {"Cy": 500.0}


def test_no_one_selected_allocates_nothing():
    assert allocate_split(500.0, [], {"Ced": 165.0}) == {}


@pytest.mark.parametrize(
    "total,people,fixed",
    [
        (1258.13, ["A", "B", "C"], {"A": 300.0}),
        (3224.29, ["A", "B", "C", "D"], {"B": 1000.0, "C": 24.29}),
        (0.03, ["A", "B"], {}),
        (22859.96, ["A", "B", "C", "D", "E"], {"E": 2250.0}),
    ],
)
def test_rows_always_foot_when_someone_is_on_auto(total, people, fixed):
    split = allocate_split(total, people, fixed)

    assert unallocated(total, split) == 0.0
