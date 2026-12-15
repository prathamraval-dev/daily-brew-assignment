"""Fail-closed, file-locked Gemini quota tracker and reservation journal."""

from __future__ import annotations

import contextlib
import json
import math
import os
import shutil
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any, Callable, Iterator

from part_b.providers.base import (
    BudgetExceededError,
    QuotaExhaustedError,
    QuotaStateError,
    RateLimitError,
)
from part_b.providers.config import (
    ALLOWED_PROVIDERS,
    HARD_BUDGET_CEILING_INR,
    PricingRatesINR,
    QuotaLimits,
    validate_live_pricing_and_budget,
    validate_positive_pricing,
)

if os.name == "nt":
    import msvcrt
else:
    import fcntl


RESERVATION_STATUSES = (
    "pending",
    "completed",
    "failed_before_dispatch",
    "ambiguous",
    "manually_resolved",
)

RESOLUTION_OUTCOMES = (
    "confirmed_consumed",
    "confirmed_not_consumed",
    "unknown",
)


def _nth_weekday_of_month(year: int, month: int, weekday: int, n: int) -> datetime:
    """Return midnight UTC datetime for the nth weekday (Mon=0..Sun=6) of a month."""
    first = datetime(year, month, 1, tzinfo=timezone.utc)
    offset = (weekday - first.weekday()) % 7
    day = 1 + offset + (n - 1) * 7
    return datetime(year, month, day, tzinfo=timezone.utc)


class _PacificTimezone(tzinfo):
    """Stdlib US Pacific timezone (PST UTC-8 / PDT UTC-7) fallback when tzdata is absent."""

    _PST = timedelta(hours=-8)
    _PDT = timedelta(hours=-7)

    def _is_dst_utc(self, utc_dt: datetime) -> bool:
        year = utc_dt.year
        dst_start_utc = _nth_weekday_of_month(year, 3, 6, 2).replace(hour=10)
        dst_end_utc = _nth_weekday_of_month(year, 11, 6, 1).replace(hour=9)
        naive_utc = utc_dt.replace(tzinfo=None)
        return dst_start_utc.replace(tzinfo=None) <= naive_utc < dst_end_utc.replace(tzinfo=None)

    def fromutc(self, dt: datetime) -> datetime:
        offset = self._PDT if self._is_dst_utc(dt) else self._PST
        return (dt.replace(tzinfo=None) + offset).replace(tzinfo=self)

    def utcoffset(self, dt: datetime | None) -> timedelta:
        if dt is None:
            return self._PST
        naive = dt.replace(tzinfo=None)
        year = naive.year
        dst_start_local = _nth_weekday_of_month(year, 3, 6, 2).replace(tzinfo=None, hour=2)
        dst_end_local = _nth_weekday_of_month(year, 11, 6, 1).replace(tzinfo=None, hour=2)
        return self._PDT if dst_start_local <= naive < dst_end_local else self._PST

    def dst(self, dt: datetime | None) -> timedelta:
        return timedelta(hours=1) if self.utcoffset(dt) == self._PDT else timedelta(0)

    def tzname(self, dt: datetime | None) -> str:
        return "PDT" if self.utcoffset(dt) == self._PDT else "PST"


def _resolve_pacific_tz() -> tzinfo:
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo("America/Los_Angeles")
    except Exception:
        return _PacificTimezone()


PACIFIC_TZ: tzinfo = _resolve_pacific_tz()


def gemini_day_key(now: float) -> str:
    """Gemini RPD quotas reset at midnight US Pacific Time (PST/PDT) per Google docs."""
    return datetime.fromtimestamp(now, tz=PACIFIC_TZ).strftime("%Y-%m-%d")


def estimate_tokens(text: str) -> int:
    """Conservatively estimate token count (~4 chars/token) for pre-flight TPM/TPD checks.

    Note: character-based estimation is a local heuristic and can differ from exact
    provider tokenization; post-call reconciliation uses actual API counts when returned.
    """
    cleaned = text.strip()
    if not cleaned:
        return 0
    return max(1, math.ceil(len(cleaned) / 4))


_THREAD_LOCKS_GUARD = threading.Lock()
_THREAD_LOCKS: dict[str, threading.Lock] = {}


def _get_thread_lock(path: Path) -> threading.Lock:
    key = os.path.abspath(str(path))
    with _THREAD_LOCKS_GUARD:
        lock = _THREAD_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _THREAD_LOCKS[key] = lock
        return lock


@contextlib.contextmanager
def _acquire_file_lock(lock_path: Path, timeout_s: float = 10.0) -> Iterator[None]:
    """Serialize state access across threads and processes using a companion lock file."""
    thread_lock = _get_thread_lock(lock_path)
    if not thread_lock.acquire(timeout=timeout_s):
        raise QuotaStateError("Timed out acquiring in-process quota lock.")
    try:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            if os.name == "nt":
                os.lseek(fd, 0, os.SEEK_END)
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"\0")
                deadline = time.monotonic() + timeout_s
                while True:
                    try:
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                        break
                    except OSError as exc:
                        if time.monotonic() >= deadline:
                            raise QuotaStateError(
                                "Timed out waiting for quota file lock."
                            ) from exc
                        time.sleep(0.005)
                try:
                    yield
                finally:
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(fd, fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)
    finally:
        thread_lock.release()


def _is_non_negative_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_non_negative_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
        and float(value) >= 0.0
    )


@dataclass(frozen=True)
class QuotaReservation:
    """Unique pre-flight reservation tracked in the persistent journal."""

    reservation_id: str
    provider: str
    model: str
    created_at: float
    estimated_input_tokens: int
    reserved_output_tokens: int
    reserved_total_tokens: int
    estimated_cost_inr: float
    status: str = "pending"


class QuotaTracker:
    """Fail-closed persistent quota, budget, and reservation journal tracker."""

    STATE_VERSION = 2

    def __init__(
        self,
        state_path: str | Path,
        *,
        anchor_path: str | Path | None = None,
        create_if_missing: bool = False,
        expected_provider: str | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.state_path = Path(state_path)
        self.anchor_path = Path(anchor_path) if anchor_path is not None else None
        self.lock_path = Path(f"{self.state_path}.lock")
        self._expected_provider = expected_provider
        self._clock = clock or time.time

        if create_if_missing:
            self.initialize_if_new()
        elif self.anchor_path is not None:
            with _acquire_file_lock(self.lock_path):
                self._check_anchor_unlocked()

    def _empty_state(self) -> dict[str, Any]:
        return {
            "version": self.STATE_VERSION,
            "total_spend_inr": 0.0,
            "providers": {},
            "reservations": {},
        }

    def _read_anchor_unlocked(self) -> dict[str, Any] | None:
        if self.anchor_path is None or not self.anchor_path.exists():
            return None
        if not self.anchor_path.is_file():
            raise QuotaStateError("Quota anchor path is not a regular file.")
        try:
            data = json.loads(self.anchor_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise QuotaStateError(
                "Quota anchor file is unreadable or corrupted; refusing to reset quota history."
            ) from exc
        if not isinstance(data, dict) or not isinstance(data.get("state_path"), str):
            raise QuotaStateError(
                "Quota anchor file has invalid structure; refusing to reset quota history."
            )
        return data

    def _write_anchor_unlocked(self) -> None:
        if self.anchor_path is None:
            return
        self.anchor_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": self.STATE_VERSION,
            "state_path": str(self.state_path.resolve()),
        }
        tmp = Path(f"{self.anchor_path}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(self.anchor_path)

    def _check_anchor_unlocked(self) -> None:
        anchor = self._read_anchor_unlocked()
        if anchor is None:
            return
        recorded = Path(anchor["state_path"]).resolve()
        current = self.state_path.resolve()
        if recorded != current:
            raise QuotaStateError(
                f"Quota state path changed from {recorded} to {current}. "
                "Refusing to start a fresh quota counter silently; run explicit reset to migrate."
            )

    def _validate_state_structure(self, data: Any) -> dict[str, Any]:
        if not isinstance(data, dict):
            raise QuotaStateError("Quota state must be a JSON object.")
        if data.get("version") != self.STATE_VERSION:
            raise QuotaStateError("Quota state has unsupported or missing version.")
        if not _is_non_negative_number(data.get("total_spend_inr")):
            raise QuotaStateError("Quota state total_spend_inr is invalid or negative.")
        providers = data.get("providers")
        if not isinstance(providers, dict):
            raise QuotaStateError("Quota state providers must be an object.")
        reservations = data.get("reservations")
        if not isinstance(reservations, dict):
            raise QuotaStateError("Quota state reservations must be an object.")

        for prov_name, entry in providers.items():
            if prov_name not in ALLOWED_PROVIDERS:
                raise QuotaStateError(
                    f"Unexpected provider {prov_name!r} found in quota state.",
                    provider=str(prov_name),
                )
            if not isinstance(entry, dict):
                raise QuotaStateError(
                    f"Invalid entry structure for provider {prov_name!r}.",
                    provider=prov_name,
                )
            model = entry.get("model")
            date = entry.get("date")
            if not isinstance(model, str) or not model.strip():
                raise QuotaStateError(
                    f"Missing or invalid model in quota state for {prov_name!r}.",
                    provider=prov_name,
                )
            if not isinstance(date, str) or len(date) != 10:
                raise QuotaStateError(
                    f"Missing or invalid date in quota state for {prov_name!r}.",
                    provider=prov_name,
                )
            if not _is_non_negative_int(entry.get("requests_today")):
                raise QuotaStateError(
                    f"Invalid requests_today in quota state for {prov_name!r}.",
                    provider=prov_name,
                )
            if not _is_non_negative_int(entry.get("tokens_today")):
                raise QuotaStateError(
                    f"Invalid tokens_today in quota state for {prov_name!r}.",
                    provider=prov_name,
                )
            if not _is_non_negative_number(entry.get("spend_inr_today", 0.0)):
                raise QuotaStateError(
                    f"Invalid spend_inr_today in quota state for {prov_name!r}.",
                    provider=prov_name,
                )
            if not _is_non_negative_number(entry.get("blocked_until", 0.0)):
                raise QuotaStateError(
                    f"Invalid blocked_until in quota state for {prov_name!r}.",
                    provider=prov_name,
                )
            if not isinstance(entry.get("daily_exhausted", False), bool):
                raise QuotaStateError(
                    f"Invalid daily_exhausted flag in quota state for {prov_name!r}.",
                    provider=prov_name,
                )
            recent = entry.get("recent_requests")
            if not isinstance(recent, list):
                raise QuotaStateError(
                    f"Invalid recent_requests in quota state for {prov_name!r}.",
                    provider=prov_name,
                )
            for item in recent:
                if (
                    not isinstance(item, dict)
                    or not isinstance(item.get("id"), str)
                    or not item["id"].strip()
                    or not _is_non_negative_number(item.get("ts"))
                    or not _is_non_negative_int(item.get("tokens"))
                ):
                    raise QuotaStateError(
                        f"Corrupted recent_requests item in quota state for {prov_name!r}.",
                        provider=prov_name,
                    )

        for res_id, res in reservations.items():
            if not isinstance(res, dict):
                raise QuotaStateError(f"Invalid reservation record for {res_id!r}.")
            if res.get("reservation_id") != res_id:
                raise QuotaStateError(f"Mismatched reservation_id key for {res_id!r}.")
            if res.get("provider") not in ALLOWED_PROVIDERS:
                raise QuotaStateError(f"Invalid reservation provider for {res_id!r}.")
            if not isinstance(res.get("model"), str) or not res["model"].strip():
                raise QuotaStateError(f"Invalid reservation model for {res_id!r}.")
            if res.get("status") not in RESERVATION_STATUSES:
                raise QuotaStateError(f"Invalid reservation status for {res_id!r}.")
            resolved_outcome = res.get("resolved_outcome")
            if resolved_outcome is not None and resolved_outcome not in RESOLUTION_OUTCOMES:
                raise QuotaStateError(f"Invalid resolved_outcome for {res_id!r}.")
            history = res.get("resolution_history", [])
            if not isinstance(history, list):
                raise QuotaStateError(f"Invalid resolution_history for {res_id!r}.")
            for int_field in (
                "estimated_input_tokens",
                "reserved_output_tokens",
                "reserved_total_tokens",
                "accounted_tokens",
            ):
                if not _is_non_negative_int(res.get(int_field)):
                    raise QuotaStateError(
                        f"Invalid {int_field} in reservation {res_id!r}."
                    )
            for num_field in (
                "created_at",
                "updated_at",
                "estimated_cost_inr",
                "accounted_cost_inr",
            ):
                if not _is_non_negative_number(res.get(num_field)):
                    raise QuotaStateError(
                        f"Invalid {num_field} in reservation {res_id!r}."
                    )
        return data

    def _load_state_unlocked(self) -> dict[str, Any]:
        self._check_anchor_unlocked()
        if not self.state_path.exists():
            raise QuotaStateError(
                f"Quota state file {self.state_path} is missing. "
                "Fail-closed: initialize a new tracker or perform an explicit recovery reset."
            )
        if not self.state_path.is_file():
            raise QuotaStateError(
                f"Quota state path {self.state_path} is not a regular file."
            )
        try:
            raw = self.state_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise QuotaStateError(
                f"Quota state file {self.state_path} is unreadable."
            ) from exc
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise QuotaStateError(
                f"Quota state file {self.state_path} contains malformed JSON. "
                "Refusing to auto-reset; run explicit recovery reset."
            ) from exc
        return self._validate_state_structure(parsed)

    def _save_state_unlocked(self, state: dict[str, Any]) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = Path(
            f"{self.state_path}.{os.getpid()}.{threading.get_ident()}.tmp"
        )
        tmp_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
        tmp_path.replace(self.state_path)

    def initialize_if_new(self) -> None:
        """Initialize a brand-new state file only if missing and no anchor points elsewhere."""
        with _acquire_file_lock(self.lock_path):
            self._check_anchor_unlocked()
            if self.state_path.exists():
                self._load_state_unlocked()
                return
            self._save_state_unlocked(self._empty_state())
            self._write_anchor_unlocked()

    def reset_state(self, *, confirm: bool = False, reason: str = "") -> Path | None:
        """Deliberately reset quota state after backing up any existing/corrupted state file."""
        if confirm is not True:
            raise QuotaStateError(
                "Explicit quota reset refused without confirm=True."
            )
        backup_path: Path | None = None
        with _acquire_file_lock(self.lock_path):
            if self.state_path.exists():
                if not self.state_path.is_file():
                    raise QuotaStateError(
                        f"Cannot back up non-file quota state path {self.state_path}."
                    )
                stamp = int(self._clock() * 1000)
                backup_path = Path(f"{self.state_path}.bak.{stamp}")
                shutil.copy2(self.state_path, backup_path)
            fresh = self._empty_state()
            if reason.strip():
                fresh["last_reset_reason"] = reason.strip()
            self._save_state_unlocked(fresh)
            self._write_anchor_unlocked()
        return backup_path

    def _get_provider_entry_unlocked(
        self,
        state: dict[str, Any],
        provider: str,
        model: str,
        now: float,
    ) -> dict[str, Any]:
        if provider not in ALLOWED_PROVIDERS:
            raise QuotaStateError(
                f"Unexpected provider {provider!r}.", provider=provider
            )
        if self._expected_provider and provider != self._expected_provider:
            raise QuotaStateError(
                f"Provider mismatch: expected {self._expected_provider!r}, got {provider!r}.",
                provider=provider,
            )

        today = gemini_day_key(now)
        providers = state["providers"]
        entry = providers.get(provider)
        if entry is None:
            entry = {
                "model": model,
                "date": today,
                "requests_today": 0,
                "tokens_today": 0,
                "spend_inr_today": 0.0,
                "recent_requests": [],
                "blocked_until": 0.0,
                "daily_exhausted": False,
            }
            providers[provider] = entry
        else:
            if entry["model"] != model:
                raise QuotaStateError(
                    f"Model mismatch for provider {provider!r}: state expects "
                    f"{entry['model']!r}, got {model!r}. Run explicit reset to switch models.",
                    provider=provider,
                )
            if entry["date"] != today:
                entry = {
                    "model": model,
                    "date": today,
                    "requests_today": 0,
                    "tokens_today": 0,
                    "spend_inr_today": 0.0,
                    "recent_requests": [],
                    "blocked_until": 0.0,
                    "daily_exhausted": False,
                }
                providers[provider] = entry

        # Prune events older than 60 seconds for rolling per-minute windows.
        cutoff = now - 60.0
        entry["recent_requests"] = [
            item for item in entry["recent_requests"] if float(item["ts"]) > cutoff
        ]
        return entry

    def get_usage_snapshot(
        self,
        provider: str,
        model: str | None = None,
    ) -> dict[str, Any]:
        """Return current daily, trailing-minute, cumulative spend, and unresolved counts."""
        with _acquire_file_lock(self.lock_path):
            now = self._clock()
            state = self._load_state_unlocked()
            entry = state["providers"].get(provider)
            if entry is None:
                if model is None:
                    raise QuotaStateError(
                        f"No quota state entry recorded for provider {provider!r}.",
                        provider=provider,
                    )
                entry = self._get_provider_entry_unlocked(state, provider, model, now)
            else:
                effective_model = model or entry["model"]
                entry = self._get_provider_entry_unlocked(
                    state, provider, effective_model, now
                )
            recent = entry["recent_requests"]
            unresolved = [
                r
                for r in state["reservations"].values()
                if r["provider"] == provider and r["status"] in ("pending", "ambiguous")
            ]
            return {
                "model": entry["model"],
                "date": entry["date"],
                "requests_today": int(entry["requests_today"]),
                "tokens_today": int(entry["tokens_today"]),
                "spend_inr_today": float(entry.get("spend_inr_today", 0.0)),
                "total_spend_inr": float(state["total_spend_inr"]),
                "requests_last_minute": len(recent),
                "tokens_last_minute": sum(int(item["tokens"]) for item in recent),
                "blocked_until": float(entry.get("blocked_until", 0.0)),
                "daily_exhausted": bool(entry.get("daily_exhausted", False)),
                "unresolved_reservations": len(unresolved),
            }

    def list_reservations(
        self,
        *,
        statuses: tuple[str, ...] | None = None,
    ) -> list[dict[str, Any]]:
        """Inspect persisted reservation journal records (optionally filtered by status)."""
        with _acquire_file_lock(self.lock_path):
            state = self._load_state_unlocked()
            records = list(state["reservations"].values())
            if statuses is not None:
                records = [r for r in records if r["status"] in statuses]
            return sorted(records, key=lambda r: (float(r["created_at"]), r["reservation_id"]))

    def check_and_reserve(
        self,
        provider: str,
        model: str,
        limits: QuotaLimits,
        *,
        estimated_input_tokens: int = 0,
        pricing: PricingRatesINR | None = None,
        max_budget_inr: float = 0.0,
    ) -> QuotaReservation:
        """Validate live pricing/budget, enforce limits, and persist a UUID reservation."""
        validated_pricing = validate_live_pricing_and_budget(
            pricing, max_budget_inr, provider=provider
        )
        reserved_input = max(0, estimated_input_tokens)
        reserved_output = max(1, limits.max_output_tokens)
        reserved_total = reserved_input + reserved_output
        projected_cost = validated_pricing.estimate_cost_inr(
            reserved_input, reserved_output
        )
        if projected_cost <= 0.0:
            raise BudgetExceededError(
                "Zero-cost request estimate rejected at budget guard.",
                provider=provider,
            )

        with _acquire_file_lock(self.lock_path):
            now = self._clock()
            state = self._load_state_unlocked()
            entry = self._get_provider_entry_unlocked(state, provider, model, now)

            current_spend = float(state["total_spend_inr"])
            projected_total_spend = current_spend + projected_cost
            if (
                projected_total_spend > max_budget_inr
                or projected_total_spend >= HARD_BUDGET_CEILING_INR
            ):
                raise BudgetExceededError(
                    f"Projected spend (₹{projected_total_spend:.6f}) would exceed allowed "
                    f"local budget (₹{max_budget_inr:.2f}, ceiling < ₹{HARD_BUDGET_CEILING_INR:.0f}).",
                    provider=provider,
                )

            if entry.get("daily_exhausted"):
                raise QuotaExhaustedError(
                    f"Daily quota already exhausted for provider {provider!r} on {entry['date']}. "
                    "Stopping without automatic fallback.",
                    provider=provider,
                )

            blocked_until = float(entry.get("blocked_until", 0.0))
            if blocked_until > now:
                remaining = round(blocked_until - now, 2)
                raise RateLimitError(
                    f"Provider {provider!r} is in a Retry-After cooldown for {remaining}s.",
                    provider=provider,
                    status_code=429,
                    retry_after=remaining,
                )

            requests_today = int(entry["requests_today"])
            if limits.requests_per_day > 0 and requests_today >= limits.requests_per_day:
                entry["daily_exhausted"] = True
                self._save_state_unlocked(state)
                raise QuotaExhaustedError(
                    f"Configured daily request limit ({limits.requests_per_day} RPD) reached for {provider!r}.",
                    provider=provider,
                )

            tokens_today = int(entry["tokens_today"])
            if (
                limits.tokens_per_day > 0
                and tokens_today + reserved_total > limits.tokens_per_day
            ):
                entry["daily_exhausted"] = True
                self._save_state_unlocked(state)
                raise QuotaExhaustedError(
                    f"Configured daily token limit ({limits.tokens_per_day} TPD) would be exceeded "
                    f"by reservation ({tokens_today} + {reserved_total} > {limits.tokens_per_day}) for {provider!r}.",
                    provider=provider,
                )

            recent = entry["recent_requests"]
            if limits.requests_per_minute > 0 and len(recent) >= limits.requests_per_minute:
                oldest_ts = float(recent[0]["ts"])
                wait_s = max(0.1, round((oldest_ts + 60.0) - now, 2))
                raise RateLimitError(
                    f"Configured per-minute request limit ({limits.requests_per_minute} RPM) reached for {provider!r}. Retry after {wait_s}s.",
                    provider=provider,
                    status_code=429,
                    retry_after=wait_s,
                )

            tokens_last_min = sum(int(item["tokens"]) for item in recent)
            if (
                limits.tokens_per_minute > 0
                and tokens_last_min + reserved_total > limits.tokens_per_minute
            ):
                oldest_ts = float(recent[0]["ts"]) if recent else now
                wait_s = max(0.1, round((oldest_ts + 60.0) - now, 2))
                raise RateLimitError(
                    f"Configured per-minute token limit ({limits.tokens_per_minute} TPM) would be exceeded "
                    f"by reservation ({tokens_last_min} + {reserved_total} > {limits.tokens_per_minute}) for {provider!r}. Retry after {wait_s}s.",
                    provider=provider,
                    status_code=429,
                    retry_after=wait_s,
                )

            reservation_id = uuid.uuid4().hex
            entry["requests_today"] = requests_today + 1
            entry["tokens_today"] = tokens_today + reserved_total
            entry["spend_inr_today"] = round(
                float(entry.get("spend_inr_today", 0.0)) + projected_cost, 8
            )
            state["total_spend_inr"] = round(current_spend + projected_cost, 8)
            recent.append({"id": reservation_id, "ts": now, "tokens": reserved_total})
            state["reservations"][reservation_id] = {
                "reservation_id": reservation_id,
                "provider": provider,
                "model": model,
                "created_at": now,
                "updated_at": now,
                "estimated_input_tokens": reserved_input,
                "reserved_output_tokens": reserved_output,
                "reserved_total_tokens": reserved_total,
                "estimated_cost_inr": round(projected_cost, 8),
                "actual_input_tokens": None,
                "actual_output_tokens": None,
                "accounted_tokens": reserved_total,
                "accounted_cost_inr": round(projected_cost, 8),
                "status": "pending",
                "resolved_outcome": None,
                "resolution_reason": None,
                "resolution_history": [],
            }
            self._save_state_unlocked(state)

            return QuotaReservation(
                reservation_id=reservation_id,
                provider=provider,
                model=model,
                created_at=now,
                estimated_input_tokens=reserved_input,
                reserved_output_tokens=reserved_output,
                reserved_total_tokens=reserved_total,
                estimated_cost_inr=round(projected_cost, 8),
                status="pending",
            )

    def _get_pending_record_unlocked(
        self, state: dict[str, Any], reservation_id: str
    ) -> dict[str, Any]:
        record = state["reservations"].get(reservation_id)
        if record is None:
            raise QuotaStateError(
                f"Unknown reservation_id {reservation_id!r} during reconciliation."
            )
        if record["status"] != "pending":
            raise QuotaStateError(
                f"Reservation {reservation_id!r} has status {record['status']!r}, expected 'pending'."
            )
        return record

    def reconcile_completed(
        self,
        reservation: QuotaReservation,
        *,
        input_tokens: int | None,
        output_tokens: int | None,
        response_text: str = "",
        pricing: PricingRatesINR,
        limits: QuotaLimits | None = None,
    ) -> None:
        """Reconcile a completed request by reservation_id using conservative accounting."""
        _ = limits  # Kept for signature compatibility if callers pass limits.
        validated_pricing = validate_positive_pricing(
            pricing, provider=reservation.provider
        )
        accounted_in = (
            max(0, input_tokens)
            if input_tokens is not None
            else reservation.estimated_input_tokens
        )
        if output_tokens is not None:
            accounted_out = max(0, output_tokens)
        else:
            accounted_out = max(
                estimate_tokens(response_text),
                reservation.reserved_output_tokens,
            )

        reconciled_total = accounted_in + accounted_out
        reconciled_cost = round(
            validated_pricing.estimate_cost_inr(accounted_in, accounted_out), 8
        )

        with _acquire_file_lock(self.lock_path):
            now = self._clock()
            state = self._load_state_unlocked()
            record = self._get_pending_record_unlocked(state, reservation.reservation_id)
            entry = self._get_provider_entry_unlocked(
                state,
                reservation.provider,
                reservation.model,
                now,
            )

            token_delta = reconciled_total - int(record["accounted_tokens"])
            cost_delta = reconciled_cost - float(record["accounted_cost_inr"])
            entry["tokens_today"] = max(0, int(entry["tokens_today"]) + token_delta)
            entry["spend_inr_today"] = max(
                0.0, round(float(entry.get("spend_inr_today", 0.0)) + cost_delta, 8)
            )
            state["total_spend_inr"] = max(
                0.0, round(float(state["total_spend_inr"]) + cost_delta, 8)
            )
            for item in entry["recent_requests"]:
                if item["id"] == reservation.reservation_id:
                    item["tokens"] = reconciled_total
                    break

            record["actual_input_tokens"] = input_tokens
            record["actual_output_tokens"] = output_tokens
            record["accounted_tokens"] = reconciled_total
            record["accounted_cost_inr"] = reconciled_cost
            record["status"] = "completed"
            record["updated_at"] = now
            self._save_state_unlocked(state)

    def mark_failed_before_dispatch(
        self,
        reservation: QuotaReservation,
        *,
        reason: str,
        limits: QuotaLimits | None = None,
    ) -> None:
        """Release reserved tokens/cost ONLY when non-execution is conclusively established."""
        _ = limits
        with _acquire_file_lock(self.lock_path):
            now = self._clock()
            state = self._load_state_unlocked()
            record = self._get_pending_record_unlocked(state, reservation.reservation_id)
            entry = self._get_provider_entry_unlocked(
                state,
                reservation.provider,
                reservation.model,
                now,
            )

            released_tokens = int(record["accounted_tokens"])
            released_cost = float(record["accounted_cost_inr"])
            entry["tokens_today"] = max(0, int(entry["tokens_today"]) - released_tokens)
            entry["spend_inr_today"] = max(
                0.0, round(float(entry.get("spend_inr_today", 0.0)) - released_cost, 8)
            )
            state["total_spend_inr"] = max(
                0.0, round(float(state["total_spend_inr"]) - released_cost, 8)
            )
            for item in entry["recent_requests"]:
                if item["id"] == reservation.reservation_id:
                    item["tokens"] = 0
                    break

            record["accounted_tokens"] = 0
            record["accounted_cost_inr"] = 0.0
            record["status"] = "failed_before_dispatch"
            record["resolution_reason"] = reason
            record["updated_at"] = now
            self._save_state_unlocked(state)

    def mark_ambiguous(
        self,
        reservation: QuotaReservation,
        *,
        reason: str,
    ) -> None:
        """Preserve full reservation and mark ambiguous when execution cannot be ruled out."""
        with _acquire_file_lock(self.lock_path):
            now = self._clock()
            state = self._load_state_unlocked()
            record = self._get_pending_record_unlocked(state, reservation.reservation_id)
            record["status"] = "ambiguous"
            record["resolution_reason"] = reason
            record["updated_at"] = now
            self._save_state_unlocked(state)

    def resolve_reservation(
        self,
        reservation_id: str,
        *,
        confirm: bool = False,
        reason: str = "",
        outcome: str = "confirmed_consumed",
        actual_input_tokens: int | None = None,
        actual_output_tokens: int | None = None,
        pricing: PricingRatesINR | None = None,
    ) -> dict[str, Any]:
        """Idempotently resolve a pending/ambiguous reservation without erasing confirmed spend."""
        if confirm is not True:
            raise QuotaStateError(
                "Manual reservation resolution requires confirm=True."
            )
        cleaned_reason = reason.strip()
        if not cleaned_reason:
            raise QuotaStateError(
                "Manual reservation resolution requires a non-empty reason."
            )
        if outcome not in RESOLUTION_OUTCOMES:
            allowed = ", ".join(RESOLUTION_OUTCOMES)
            raise QuotaStateError(
                f"Invalid resolution outcome {outcome!r}; expected one of: {allowed}."
            )

        with _acquire_file_lock(self.lock_path):
            now = self._clock()
            state = self._load_state_unlocked()
            record = state["reservations"].get(reservation_id)
            if record is None:
                raise QuotaStateError(f"Unknown reservation_id {reservation_id!r}.")

            # Idempotency: repeated finalization with the same outcome does not double-mutate.
            if record["status"] == "manually_resolved":
                prior_outcome = record.get("resolved_outcome")
                if prior_outcome == outcome:
                    return dict(record)
                raise QuotaStateError(
                    f"Reservation {reservation_id!r} was already manually resolved as "
                    f"{prior_outcome!r}; refusing to overwrite historical resolution with {outcome!r}."
                )

            if record["status"] not in ("pending", "ambiguous"):
                raise QuotaStateError(
                    f"Reservation {reservation_id!r} has status {record['status']!r} and cannot be manually resolved."
                )

            old_tokens = int(record["accounted_tokens"])
            old_cost = float(record["accounted_cost_inr"])
            history = list(record.get("resolution_history", []))

            if outcome == "unknown":
                # Keep ambiguous and fully reserved; do not release tokens or spend.
                record["status"] = "ambiguous"
                record["resolved_outcome"] = "unknown"
                record["resolution_reason"] = f"unknown: {cleaned_reason}"
                record["updated_at"] = now
                history.append(
                    {
                        "outcome": "unknown",
                        "reason": cleaned_reason,
                        "resolved_at": now,
                        "accounted_tokens": old_tokens,
                        "accounted_cost_inr": old_cost,
                    }
                )
                record["resolution_history"] = history
                self._save_state_unlocked(state)
                return dict(record)

            if outcome == "confirmed_not_consumed":
                new_tokens = 0
                new_cost = 0.0
                record["actual_input_tokens"] = 0
                record["actual_output_tokens"] = 0
            else:
                # confirmed_consumed: never erase or reduce already-recorded cost.
                if actual_input_tokens is not None or actual_output_tokens is not None:
                    validated_pricing = validate_positive_pricing(
                        pricing, provider=record["provider"]
                    )
                    if actual_input_tokens is not None and not _is_non_negative_int(
                        actual_input_tokens
                    ):
                        raise QuotaStateError(
                            "actual_input_tokens must be a non-negative integer."
                        )
                    if actual_output_tokens is not None and not _is_non_negative_int(
                        actual_output_tokens
                    ):
                        raise QuotaStateError(
                            "actual_output_tokens must be a non-negative integer."
                        )
                    eff_in = (
                        actual_input_tokens
                        if actual_input_tokens is not None
                        else int(record["estimated_input_tokens"])
                    )
                    eff_out = (
                        actual_output_tokens
                        if actual_output_tokens is not None
                        else int(record["reserved_output_tokens"])
                    )
                    calc_tokens = eff_in + eff_out
                    calc_cost = round(
                        validated_pricing.estimate_cost_inr(eff_in, eff_out), 8
                    )
                    if calc_cost <= 0.0:
                        raise QuotaStateError(
                            "Confirmed consumed reservation cost must be strictly > 0."
                        )
                    new_tokens = max(old_tokens, calc_tokens)
                    new_cost = max(old_cost, calc_cost)
                    record["actual_input_tokens"] = actual_input_tokens
                    record["actual_output_tokens"] = actual_output_tokens
                else:
                    if old_cost <= 0.0:
                        raise QuotaStateError(
                            "Cannot finalize confirmed_consumed reservation with zero recorded cost."
                        )
                    new_tokens = old_tokens
                    new_cost = old_cost

            token_delta = new_tokens - old_tokens
            cost_delta = new_cost - old_cost
            state["total_spend_inr"] = max(
                0.0, round(float(state["total_spend_inr"]) + cost_delta, 8)
            )
            entry = state["providers"].get(record["provider"])
            if entry is not None:
                res_day = gemini_day_key(float(record["created_at"]))
                if entry.get("date") == res_day:
                    entry["tokens_today"] = max(
                        0, int(entry["tokens_today"]) + token_delta
                    )
                    entry["spend_inr_today"] = max(
                        0.0,
                        round(float(entry.get("spend_inr_today", 0.0)) + cost_delta, 8),
                    )
                for item in entry["recent_requests"]:
                    if item["id"] == reservation_id:
                        item["tokens"] = new_tokens
                        break

            record["accounted_tokens"] = new_tokens
            record["accounted_cost_inr"] = new_cost
            record["status"] = "manually_resolved"
            record["resolved_outcome"] = outcome
            record["resolution_reason"] = f"{outcome}: {cleaned_reason}"
            record["updated_at"] = now
            history.append(
                {
                    "outcome": outcome,
                    "reason": cleaned_reason,
                    "resolved_at": now,
                    "accounted_tokens": new_tokens,
                    "accounted_cost_inr": new_cost,
                }
            )
            record["resolution_history"] = history
            self._save_state_unlocked(state)
            return dict(record)

    def record_rate_limit(
        self,
        provider: str,
        model: str,
        *,
        retry_after: float | None = None,
        daily_exhausted: bool = False,
        limits: QuotaLimits | None = None,
    ) -> None:
        """Persist HTTP 429 cooldown or daily exhaustion so interrupted runs respect limits."""
        _ = limits
        with _acquire_file_lock(self.lock_path):
            now = self._clock()
            state = self._load_state_unlocked()
            entry = self._get_provider_entry_unlocked(state, provider, model, now)
            if daily_exhausted:
                entry["daily_exhausted"] = True
            if retry_after is not None and retry_after > 0:
                entry["blocked_until"] = max(
                    float(entry.get("blocked_until", 0.0)),
                    now + float(retry_after),
                )
            self._save_state_unlocked(state)
