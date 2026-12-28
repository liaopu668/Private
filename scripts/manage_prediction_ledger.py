"""Append prediction/result JSON records or evaluate a JSONL forecast ledger."""
import argparse
import json
from pathlib import Path

from football_agi.prediction_ledger import (
    append_prediction, append_result, evaluate_ledger,
)


def _load_json(path):
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    prediction = sub.add_parser("add-prediction")
    prediction.add_argument("--ledger", required=True)
    prediction.add_argument("--input", required=True,
                            help="JSON file containing one immutable prediction snapshot")

    result = sub.add_parser("add-result")
    result.add_argument("--ledger", required=True)
    result.add_argument("--input", required=True,
                        help="JSON file containing one separately verified match result")

    evaluate = sub.add_parser("evaluate")
    evaluate.add_argument("--ledger", required=True)

    args = parser.parse_args()
    if args.command == "add-prediction":
        output = append_prediction(args.ledger, _load_json(args.input))
    elif args.command == "add-result":
        output = append_result(args.ledger, _load_json(args.input))
    else:
        output = evaluate_ledger(args.ledger)
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
