import sys
from pathlib import Path

from pipeline.db import connect

QUERY_DIR = Path(__file__).resolve().parent.parent / "sql" / "queries"


def to_markdown(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    for row in rows:
        lines.append("| " + " | ".join("" if value is None else str(value) for value in row) + " |")
    return "\n".join(lines)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    with connect() as conn:
        for path in sorted(QUERY_DIR.glob("*.sql")):
            cur = conn.execute(path.read_text(encoding="utf-8"))
            headers = [column.name for column in cur.description]
            print(f"\n{path.name}\n")
            print(to_markdown(headers, cur.fetchall()))


if __name__ == "__main__":
    main()
