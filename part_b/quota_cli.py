"""Operator CLI for inspecting, recovering, or resolving local quota state."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from part_b.providers.config import DEFAULT_QUOTA_ANCHOR_PATH, DEFAULT_QUOTA_STATE_PATH
from part_b.providers.quota import QuotaTracker


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Inspect, reset, or manually resolve local quota journal state."
    )
    parser.add_argument(
        "--state-path",
        default=os.environ.get("LLM_QUOTA_STATE_PATH", DEFAULT_QUOTA_STATE_PATH),
    )
    parser.add_argument(
        "--anchor-path",
        default=os.environ.get("LLM_QUOTA_ANCHOR_PATH", DEFAULT_QUOTA_ANCHOR_PATH),
    )
    parser.add_argument(
        "--inspect-unresolved",
        action="store_true",
        help="Print all pending or ambiguous reservations.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Back up existing/corrupted state and initialize a clean state file.",
    )
    parser.add_argument(
        "--resolve-id",
        default=None,
        help="Reservation ID to manually mark as resolved.",
    )
    parser.add_argument(
        "--outcome",
        choices=("confirmed_consumed", "confirmed_not_consumed", "unknown"),
        default="confirmed_consumed",
        help="Resolution outcome when --resolve-id is used.",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Required confirmation flag for --reset or --resolve-id.",
    )
    parser.add_argument(
        "--reason",
        default="",
        help="Audit reason recorded for reset or manual resolution.",
    )
    args = parser.parse_args(argv)

    tracker = QuotaTracker(
        args.state_path,
        anchor_path=args.anchor_path or None,
        create_if_missing=False,
    )

    if args.inspect_unresolved:
        unresolved = tracker.list_reservations(statuses=("pending", "ambiguous"))
        print(json.dumps({"unresolved": unresolved}, indent=2))
        return 0

    if args.resolve_id:
        record = tracker.resolve_reservation(
            args.resolve_id,
            confirm=args.confirm,
            reason=args.reason,
            outcome=args.outcome,
        )
        print(json.dumps({"resolved": record}, indent=2))
        return 0

    if args.reset:
        backup = tracker.reset_state(
            confirm=args.confirm, reason=args.reason or "manual_recovery"
        )
        print(
            json.dumps(
                {
                    "reset": True,
                    "state_path": str(tracker.state_path),
                    "backup_path": str(backup) if backup else None,
                },
                indent=2,
            )
        )
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
