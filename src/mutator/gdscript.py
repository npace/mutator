"""GDScript constants, the forms crapper does not report.

A `const` outside any function is computed when its script loads, so a test
that loads the script runs it. Each one is a form of its own, named after the
constant, in the namespace crapper gives the file (`tools.plan`) or the inner
class (`tools.plan.Inner`). A `const` inside a function stays in that function.
GUTCheck writes no LCOV line for a `const`, so such a form is covered when any
line of its file is hit.
"""

from __future__ import annotations

from mutator.crapper_link import ensure_crapper

_BODIES = {"function_definition", "constructor_definition", "lambda"}


def constants_in_source(source: str, path: str, root: str) -> list:
    """crapper Function entries, one per `const` outside a function."""

    crapper = ensure_crapper()
    ts = crapper.languages.treesitter
    from crapper.languages.gdscript import _file_namespace
    from crapper.model import Function

    data, tree = ts.parse(source, "gdscript")
    module = _file_namespace(path, root)
    found = []
    for node in ts.descendants(tree.root_node):
        if node.type != "const_statement" or ts.inside(node, _BODIES):
            continue
        classes = ts.ancestor_names(data, node, "class_definition", "name")
        found.append(
            Function(
                name=ts.node_text(data, ts.child_of_type(node, "name")),
                namespace=".".join([module, *classes]),
                complexity=1,
                start_line=ts.start_line(node),
                end_line=ts.end_line(node),
                path=path,
                language="gdscript",
                start_byte=node.start_byte,
                end_byte=node.end_byte,
            )
        )
    return found
