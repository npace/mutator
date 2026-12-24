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


CONSTANTS = """const TerrainShape = preload("res://tools/terrain_shape.gd")
const WATER_COLLIDE_ABOVE := 0.62
const _HIDDEN := [1.0, 2]

class Inner:
\tconst SPACING := 14.0

func _helper():
\tconst LOCAL := 3
\treturn LOCAL
"""


def test_a_top_level_const_is_its_own_form_and_a_local_const_stays_in_its_function(tmp_path):
    sites = _sites(tmp_path, CONSTANTS)
    owners = {(site.namespace, site.form_id, site.original, site.mutant) for site in sites}
    assert owners == {
        ("tools.plan", "defn/WATER_COLLIDE_ABOVE", "0.62", "0.31"),
        ("tools.plan", "defn-/_HIDDEN", "1.0", "0.5"),
        ("tools.plan", "defn-/_HIDDEN", "2", "1"),
        ("tools.plan.Inner", "defn/SPACING", "14.0", "7.0"),
        ("tools.plan", "defn-/_helper", "3", "1"),
    }


def test_a_const_is_covered_once_its_script_loads(tmp_path):
    from mutator.engine import _covered

    sites = {site.original: site for site in _sites(tmp_path, CONSTANTS)}
    assert _covered(sites["0.62"], {9}, ignore_coverage=False)
    assert not _covered(sites["0.62"], set(), ignore_coverage=False)
    assert not _covered(sites["0.62"], None, ignore_coverage=False)
    assert not _covered(sites["3"], {10}, ignore_coverage=False)


def test_an_underscore_name_is_private_except_the_constructor(tmp_path):
    source = """func _init():
\treturn 2

func _ready():
\treturn 2

func place():
\treturn 2
"""
    forms = {site.form_id for site in _sites(tmp_path, source)}
    assert forms == {"defn/_init", "defn-/_ready", "defn/place"}


def test_godot_runs_the_project_test_runner_headless_where_project_godot_is(tmp_path):
    from mutator.runner import test_plan

    root = tmp_path / "repo"
    game = root / "game"
    source = game / "tools" / "plan.gd"
    source.parent.mkdir(parents=True)
    source.write_text("func f():\n\treturn 1\n", encoding="utf-8")
    (game / "project.godot").write_text("config_version=5\n", encoding="utf-8")
    command, directory = test_plan(root, source, "gdscript", None)
    assert command == ["godot", "--headless", "--path", ".", "-s", "res://tests/run_tests.gd"]
    assert directory == game.resolve()
