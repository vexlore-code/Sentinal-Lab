"""Rebuild CQRS projections into a NEW database from the committed event stream."""

import argparse
import json
from pathlib import Path
from backend.adapters.sqlite_store import SQLiteStore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-path", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--through", type=int)
    args = parser.parse_args()
    if not Path(args.database_path).is_file():
        parser.error("Source database does not exist")
    print(
        json.dumps(
            SQLiteStore(args.database_path).rebuild(args.output, args.through), indent=2
        )
    )


if __name__ == "__main__":
    main()
