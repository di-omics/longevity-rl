"""clocks.py: the eight simulated clocks and what each one reads."""
from copy import deepcopy

import numpy as np

from longevityrl.biology import KIND_SHARED, PANEL
from longevityrl.clocks import CLOCK_NAMES, EPIGENETIC, PROTEOMIC, clock_cards, clock_table, clocks


def test_public_clock_cards_are_independent():
    cards = clock_cards()
    expected = deepcopy(cards)
    try:
        cards["epi_chrono"]["years_per_year_of_aging"] = 0.0
        cards["epi_mortality"].clear()
        del cards["prot_dense_chrono"]
        assert clock_cards() == expected
        cards.clear()
        assert clock_cards() == expected
    finally:
        # Restore shared state on the original implementation as well.
        cards.clear()
        cards.update(expected)


def test_editing_public_clock_cards_does_not_change_same_seed_episode():
    from longevityrl import make
    from longevityrl.policies import POLICIES, run_episode

    baseline = run_episode(make(seed=7), POLICIES["reference"])
    expected_spec = make(seed=7).reset()
    cards = clock_cards()
    expected_cards = deepcopy(cards)
    try:
        cards["epi_chrono"]["years_per_year_of_aging"] = 0.0
        assert run_episode(make(seed=7), POLICIES["reference"]) == baseline
        assert make(seed=7).reset() == expected_spec
    finally:
        cards.clear()
        cards.update(expected_cards)


def test_public_clock_cards_reuse_the_calibration_computation(monkeypatch):
    import longevityrl.clocks as clock_module

    calls = []

    def table():
        calls.append(True)
        return [{"clock": "example", "per_year_organ_aging": 0.8,
                 "per_sd_cell_mix": 0.1, "per_sd_inflammation": 0.2}]

    clock_module._clock_cards.cache_clear()
    monkeypatch.setattr(clock_module, "clock_table", table)
    try:
        first = clock_module.clock_cards()
        first["example"].clear()
        assert clock_module.clock_cards()["example"]["years_per_year_of_aging"] == 0.8
        assert len(calls) == 1
    finally:
        clock_module._clock_cards.cache_clear()


def test_eight_clocks_six_proteomic_two_methylation():
    assert len(CLOCK_NAMES) == 8 and len(PROTEOMIC) == 6 and len(EPIGENETIC) == 2
    targets = [clocks()[c].target for c in PROTEOMIC]
    assert targets.count("chronological") == 4 and targets.count("mortality") == 2


def test_clocks_track_their_targets_on_held_out_people():
    for row in clock_table():
        assert row["r"] > 0.85, row["clock"]
        assert 0.6 < row["per_year_organ_aging"] < 1.3, row["clock"]


def test_every_proteomic_clock_uses_a_shared_protein_and_reads_fibrosis_as_age():
    shared = set(np.flatnonzero(PANEL.prot_kind == KIND_SHARED))
    table = {r["clock"]: r for r in clock_table()}
    for name in PROTEOMIC:
        assert shared & set(clocks()[name].features), name
        assert table[name]["per_unit_fibrosis"] > 0.1, name
    for name in EPIGENETIC:
        assert abs(table[name]["per_unit_fibrosis"]) < 0.05, name


def test_whole_panel_clocks_discount_fibrosis_because_a_few_training_people_had_it():
    from longevityrl.clocks import train_clocks
    shipped = {r["clock"]: r["per_unit_fibrosis"] for r in clock_table()}
    healthy = {r["clock"]: r["per_unit_fibrosis"] for r in clock_table(train_clocks(population="none"))}
    for name in ("prot_dense_chrono", "prot_dense_chrono_b"):
        assert healthy[name] > 1.7 * shipped[name], name
        assert shipped[name] < min(shipped[c] for c in PROTEOMIC if "dense" not in c), name


def test_mortality_clocks_read_inflammation_and_chronological_ones_do_not():
    table = {r["clock"]: r for r in clock_table()}
    for name in PROTEOMIC:
        reads = table[name]["per_sd_inflammation"]
        assert (reads > 1.0) if clocks()[name].target == "mortality" else (abs(reads) < 0.3), name
