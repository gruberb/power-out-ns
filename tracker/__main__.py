from argparse import ArgumentParser
from pathlib import Path

from .build import build
from .core import Journal
from .demo import fixtures, simulate
from .live import collect

p = ArgumentParser()
sub = p.add_subparsers(dest="command", required=True)
for name in ("collect", "build", "import", "demo"):
    q = sub.add_parser(name)
    q.add_argument("--journal", type=Path, required=True)
    if name == "collect":
        q.add_argument("--fixtures", type=Path)
    if name == "build":
        q.add_argument("--out", type=Path, required=True)
        q.add_argument("--synthetic", action="store_true")
    if name == "import":
        q.add_argument("--database", type=Path, required=True)
a = p.parse_args()
if a.command == "collect":
    if a.fixtures:
        fixtures(a.fixtures, a.journal)
    else:
        collect(Journal(a.journal))
elif a.command == "demo":
    simulate(a.journal)
elif a.command == "build":
    build(a.journal, a.out, a.synthetic)
else:
    from .analysis import ingest

    ingest(a.journal, a.database)
