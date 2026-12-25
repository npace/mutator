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


class FakeGodot:
    """Writes .godot/ the way Godot does, and fails when the script changed.

    With `hang`, a changed script runs until the timeout instead.
    """

    def __init__(self, hang: bool = False):
        self.verbose = False
        self.hang = hang
        self.dirs: list[Path] = []

    def run(self, command, cwd, timeout):
        from mutator.runner import CommandResult

        self.dirs.append(cwd)
        (cwd / ".godot" / "uid_cache.bin").write_text(str(cwd), encoding="utf-8")
        ok = (cwd / "tools" / "plan.gd").read_text(encoding="utf-8").endswith("return 2\n")
        if not ok and self.hang:
            return CommandResult(code=124, timed_out=True, seconds=timeout, output="")
        return CommandResult(code=0 if ok else 1, timed_out=False, seconds=0.01, output="")


def _files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and ".metrics" not in path.parts
    }


def _game(root: Path) -> Path:
    source = root / "tools" / "plan.gd"
    source.parent.mkdir(parents=True)
    source.write_text("func f():\n\treturn 2\n", encoding="utf-8")
    (root / "project.godot").write_text("config_version=5\n", encoding="utf-8")
    (root / ".godot").mkdir()
    (root / ".godot" / "global_script_class_cache.cfg").write_text("list=[]\n", encoding="utf-8")
    return source


def _mutate_game(source: Path, root: Path, runner):
    from mutator.engine import mutate_file

    return mutate_file(
        source,
        root,
        runner=runner,
        covered_lines=None,
        ignore_coverage=True,
        mutate_all=True,
        lines=None,
        test_command=None,
        timeout_factor=10,
        mutation_warning=50,
        baselines={},
    )


def test_a_godot_mutant_runs_in_a_full_copy_outside_the_project(tmp_path):
    root = tmp_path / "game"
    source = _game(root)
    runner = FakeGodot()
    runner.run(None, root, None)
    before = _files(root)
    result = _mutate_game(source, root, runner)
    assert result.forms[0].killed == 1
    # The setup run, the baseline in the project, then the workers.
    workers = runner.dirs[2:]
    assert workers
    for worker in workers:
        assert not worker.resolve().is_relative_to(root.resolve())
        assert not worker.exists()
    assert _files(root) == before
    assert not (root / "target").exists()


def test_a_link_to_a_folder_that_is_not_there_is_copied_as_a_link(tmp_path):
    root = tmp_path / "game"
    source = _game(root)
    (root / "art").symlink_to(tmp_path / "not-checked-out")
    runner = FakeGodot()
    runner.run(None, root, None)
    before = _files(root)
    result = _mutate_game(source, root, runner)
    assert result.forms[0].killed == 1
    assert _files(root) == before
    assert (root / "art").is_symlink()


def test_a_godot_copy_keeps_its_own_editor_cache_and_skips_build_output(tmp_path):
    from mutator.workers import create_workers

    root = tmp_path / "game"
    _game(root)
    (root / "target" / "coverage").mkdir(parents=True)
    (root / "world" / "build").mkdir(parents=True)
    (root / "world" / "build" / "level.tscn").write_text("[gd_scene]\n", encoding="utf-8")
    original = (root / "tools" / "plan.gd").read_bytes()
    [worker] = create_workers(tmp_path / "run", root, "tools/plan.gd", original, 1, copy=True)
    assert (worker / ".godot").is_dir() and not (worker / ".godot").is_symlink()
    assert (worker / ".godot" / "global_script_class_cache.cfg").read_text() == "list=[]\n"
    assert (worker / "world" / "build" / "level.tscn").is_file()
    assert not (worker / "world").is_symlink()
    assert not (worker / "target").exists()


def test_ctrl_c_stops_the_mutants_kills_godot_and_leaves_the_project_as_it_was(tmp_path):
    import os
    import signal
    import threading
    import time

    import pytest

    from mutator.engine import mutate_file
    from mutator.runner import CommandRunner

    root = tmp_path / "game"
    source = _game(root)
    source.write_text("func f():\n\treturn 2 + 3\n", encoding="utf-8")
    before = _files(root)
    log = tmp_path / "mutants.log"
    # The unmutated script passes at once. A mutant records its shell and its
    # directory, then hangs the way a looping Godot would.
    command = (
        "grep -q 'return 2 + 3' tools/plan.gd && exit 0; "
        f"echo \"$$ $(pwd)\" >> {log}; sleep 30"
    )
    started = time.monotonic()
    # A real SIGINT, as Ctrl-C sends.
    threading.Timer(1.5, os.kill, (os.getpid(), signal.SIGINT)).start()
    with pytest.raises(KeyboardInterrupt):
        mutate_file(
            source,
            root,
            runner=CommandRunner(),
            covered_lines=None,
            ignore_coverage=True,
            mutate_all=True,
            lines=None,
            test_command=command,
            timeout_factor=1000,
            mutation_warning=50,
            baselines={},
            max_workers=1,
        )
    assert time.monotonic() - started < 15
    time.sleep(0.2)
    entries = [line.split(" ", 1) for line in log.read_text().splitlines()]
    assert len(entries) == 1
    for pid, directory in entries:
        try:
            os.kill(int(pid), 0)
            alive = True
        except ProcessLookupError:
            alive = False
        assert not alive
        assert not Path(directory).exists()
    assert _files(root) == before


def test_the_file_summary_counts_each_status_and_lists_the_survivors(tmp_path):
    from mutator.model import RunResult
    from mutator.report import format_file_summary

    plan = _sites(tmp_path, "func f(a):\n\treturn a + 2 > 1\n", "tools/plan.gd")
    shape = _sites(tmp_path, "func g():\n\treturn 4\n", "tools/shape.gd")
    by_original = {site.original: site for site in plan}
    statuses = {
        by_original["+"].mutation_id: "killed",
        by_original["2"].mutation_id: "timeout",
        by_original[">"].mutation_id: "survived",
        by_original["1"].mutation_id: "uncovered",
    }
    results = [
        RunResult(path="tools/plan.gd", forms=[], written=[], sites=plan, statuses=statuses),
        RunResult(path="tools/shape.gd", forms=[], written=[], sites=shape, statuses={}),
    ]
    assert format_file_summary(results) == (
        "File            Killed  Survived  Uncovered  Timeouts\n"
        "tools/plan.gd        2         1          1         1\n"
        "tools/shape.gd       0         0          0         0\n"
        "\n"
        "Survivors:\n"
        "tools/plan.gd:2 > -> >=  [defn/f]\n"
    )


def test_a_mutant_that_hangs_is_a_timeout_counted_killed_and_saved_as_killed(tmp_path):
    from mutator.edn import loads
    from mutator.metrics import snapshot_path

    root = tmp_path / "game"
    source = _game(root)
    result = _mutate_game(source, root, FakeGodot(hang=True))
    [form] = result.forms
    assert (form.killed, form.survived, form.timeouts) == (1, 0, 1)
    assert list(result.statuses.values()) == ["timeout"]
    saved = loads(snapshot_path(root, "tools.plan").read_text(encoding="utf-8"))
    assert list(saved["outcomes"].values()) in (["killed"], [":killed"])
