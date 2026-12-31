"""Create synthetic evaluation documents in a new directory."""

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    dataset = json.loads(
        Path(__file__).with_name("cases.json").read_text(encoding="utf-8")
    )
    args.destination.mkdir(parents=False, exist_ok=False)
    for document in dataset["documents"]:
        name = document["filename"]
        if Path(name).name != name or name in {".", ".."}:
            raise ValueError("Fixture filename must be a simple filename.")
        content = document.get("text")
        if content is None:
            content = (
                document["prefix"]
                + document["repeated_text"] * document["repeat"]
                + document["suffix"]
            )
        (args.destination / name).write_text(content, encoding="utf-8")
    print(f"Created {len(dataset['documents'])} synthetic documents in "
          f"{args.destination}.")


if __name__ == "__main__":
    main()
