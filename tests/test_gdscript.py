from pathlib import Path

from mutator.functions import sites_in_file

SOURCE = """extends Node

func place(cell: Vector2i, dist: int) -> bool:
\tif not near(cell, 3) and dist >= 0 || !false:
\t\treturn -dist * 2 + 1 < 14.0
\treturn mask & (1 << dist) == 0.62 or true
"""


def _sites(tmp_path: Path, source: str = SOURCE, relative: str = "tools/plan.gd"):
    path = tmp_path / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    return sites_in_file(source, path, tmp_path, relative)


def _pairs(sites):
    return {(site.line, site.original, site.mutant) for site in sites}


def test_gdscript_uses_the_python_set_spelled_for_godot(tmp_path):
    pairs = _pairs(_sites(tmp_path))
    assert {
        (4, "not", ""),
        (4, "and", "or"),
        (4, ">=", ">"),
        (4, "||", "&&"),
        (4, "!", ""),
        (4, "false", "true"),
        (5, "-", ""),
        (5, "*", "/"),
        (5, "+", "-"),
        (5, "<", "<="),
        (6, "==", "!="),
        (6, "or", "and"),
        (6, "true", "false"),
    } <= pairs


def test_gdscript_flips_shifts(tmp_path):
    pairs = _pairs(_sites(tmp_path))
    assert (6, "<<", ">>") in pairs


def test_gdscript_halves_numbers_and_swaps_zero_and_one(tmp_path):
    pairs = _pairs(_sites(tmp_path))
    assert {
        (4, "3", "1"),
        (4, "0", "1"),
        (5, "2", "1"),
        (5, "1", "0"),
        (5, "14.0", "7.0"),
        (6, "1", "0"),
        (6, "0.62", "0.31"),
    } <= pairs


def test_gdscript_number_spellings_halve_to_plain_decimals(tmp_path):
    source = """func f():
\treturn [0x1F, 1_000, 0b110, 0.0, 1e3, 0.25]
"""
    pairs = _pairs(_sites(tmp_path, source))
    assert {
        (2, "0x1F", "15"),
        (2, "1_000", "500"),
        (2, "0b110", "3"),
        (2, "0.0", "1.0"),
        (2, "1e3", "500.0"),
        (2, "0.25", "0.125"),
    } <= pairs


def test_gdscript_leaves_strings_node_paths_and_not_in_alone(tmp_path):
    source = """func f(a):
\tprint("a + 1 < 2", $Node/Path, a not in b)
"""
    assert _pairs(_sites(tmp_path, source)) == set()
