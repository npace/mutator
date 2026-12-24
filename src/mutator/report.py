"""Text reports for a mutation run and for --scan."""

from __future__ import annotations

from mutator.model import TIMEOUT, FormResult, RunResult, Site


def _score(form: FormResult) -> str:
    if form.score is None:
        return "   n/a"
    return f"{form.score * 100:5.1f}%"


def format_results(forms: list[FormResult]) -> str:
    if not forms:
        return "No functions to mutate.\n"
    name_width = max(8, min(48, max(len(form.name) for form in forms)))
    namespace_width = max(9, min(72, max(len(form.namespace) for form in forms)))
    header = (
        f"{'Function':<{name_width}} {'Namespace':<{namespace_width}} "
        f"{'Killed':>7} {'Survived':>9} {'Uncovered':>10} {'Sites':>6} {'Score':>7}"
    )
    ordered = sorted(
        forms,
        key=lambda form: (form.score is not None, form.score or 0, -form.survived, form.name),
    )
    lines = [header, "-" * len(header)]
    killed = survived = uncovered = sites = 0
    for form in ordered:
        lines.append(
            f"{form.name:<{name_width}} {form.namespace:<{namespace_width}} "
            f"{form.killed:7d} {form.survived:9d} {form.uncovered:10d} {form.sites:6d} {_score(form)}"
        )
        killed += form.killed
        survived += form.survived
        uncovered += form.uncovered
        sites += form.sites
    executed = killed + survived
    score = "n/a" if executed == 0 else f"{(killed / executed) * 100:.1f}%"
    lines.append("-" * len(header))
    lines.append(
        f"{'Total':<{name_width}} {'':<{namespace_width}} "
        f"{killed:7d} {survived:9d} {uncovered:10d} {sites:6d} {score:>7}"
    )
    lines.append("")
    return "\n".join(lines)


def _file_counts(result: RunResult) -> tuple[int, int, int, int]:
    """Killed (timeouts included), survived, uncovered, and timeouts."""

    statuses = list(result.statuses.values())
    timeouts = statuses.count(TIMEOUT)
    killed = statuses.count("killed") + timeouts
    return killed, statuses.count("survived"), statuses.count("uncovered"), timeouts


def _survivors(results: list[RunResult]) -> list[str]:
    found = []
    for result in results:
        for site in result.sites:
            if result.statuses.get(site.mutation_id) == "survived":
                found.append(f"{site.file}:{site.line} {site.description}  [{site.form_id}]")
    return found


def format_file_summary(results: list[RunResult]) -> str:
    """One row per file, then each survivor's file, line, and mutation."""

    width = max(len("File"), *(len(result.path) for result in results))
    lines = [f"{'File':<{width}}  {'Killed':>6}  {'Survived':>8}  {'Uncovered':>9}  {'Timeouts':>8}"]
    for result in results:
        killed, survived, uncovered, timeouts = _file_counts(result)
        lines.append(
            f"{result.path:<{width}}  {killed:>6}  {survived:>8}  {uncovered:>9}  {timeouts:>8}"
        )
    survivors = _survivors(results)
    lines.append("")
    lines.append("Survivors:" if survivors else "Survivors: none")
    lines.extend(survivors)
    return "\n".join(lines) + "\n"


def format_site_log(sites: list[Site], status: dict[str, str]) -> str:
    lines = []
    for site in sites:
        label = status.get(site.mutation_id)
        if label is None:
            continue
        lines.append(f"{label.upper():9} {site.file}:{site.line} {site.description}")
    if not lines:
        return ""
    return "\n".join(lines) + "\n"


def format_scan(
    path: str, sites: list[Site], changed: set[tuple[str, str]], covered: dict[str, bool] | None
) -> str:
    lines = [f"Scan: {len(sites)} mutation sites in {path}"]
    for site in sites:
        mark = "*" if (site.namespace, site.form_id) in changed else " "
        coverage = ""
        if covered is not None and not covered.get(site.mutation_id, True):
            coverage = " uncovered"
        lines.append(f"{mark} {path}:{site.line} {site.description}{coverage}  [{site.form_id}]")
    if changed:
        lines.append("* marks a function whose text changed since the last snapshot.")
    lines.append("")
    return "\n".join(lines)
