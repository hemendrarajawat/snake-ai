"""Persistent leaderboard and high-score storage for Snake AI."""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import cast

from shared import config

DEFAULT_MAX_ENTRIES: int = 10


@dataclass(frozen=True)
class LeaderboardEntry:
    """A single recorded game score entry."""

    score: int
    mode: str = "human"
    timestamp: str = ""

    def to_dict(self) -> dict[str, object]:
        """Serialize this entry to a JSON-compatible dictionary."""
        return {
            "score": self.score,
            "mode": self.mode,
            "timestamp": self.timestamp,
        }


def _parse_entry(raw: object) -> LeaderboardEntry | None:
    """Parse a raw JSON object into a LeaderboardEntry, or None if invalid."""
    if not isinstance(raw, dict):
        return None
    data = cast(dict[object, object], raw)
    raw_score = data.get("score")
    if isinstance(raw_score, bool) or not isinstance(raw_score, int) or raw_score < 0:
        return None
    raw_mode = data.get("mode", "human")
    mode = raw_mode if isinstance(raw_mode, str) and raw_mode else "human"
    raw_ts = data.get("timestamp", "")
    timestamp = raw_ts if isinstance(raw_ts, str) else ""
    return LeaderboardEntry(score=raw_score, mode=mode, timestamp=timestamp)


class Leaderboard:
    """Loads, updates, and persists high scores in a JSON file."""

    path: Path
    max_entries: int
    _high_score: int
    _entries: list[LeaderboardEntry]

    def __init__(
        self,
        path: Path | None = None,
        max_entries: int = DEFAULT_MAX_ENTRIES,
    ) -> None:
        """Initialize the leaderboard store and load existing records safely."""
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1.")
        self.path = Path(path) if path is not None else config.LEADERBOARD_PATH
        self.max_entries = max_entries
        self._high_score = 0
        self._entries = []
        self.load()

    @property
    def high_score(self) -> int:
        """Return the highest persisted score across all entries."""
        return self._high_score

    @property
    def entries(self) -> list[LeaderboardEntry]:
        """Return a copy of the sorted leaderboard entries."""
        return list(self._entries)

    def load(self) -> int:
        """Load scores from disk, falling back safely if missing or corrupt."""
        self._high_score = 0
        self._entries = []

        if not self.path.exists():
            return self._high_score

        try:
            raw_text = self.path.read_text(encoding="utf-8")
            raw_payload: object = json.loads(raw_text)
        except (OSError, json.JSONDecodeError, ValueError):
            return self._high_score

        if not isinstance(raw_payload, dict):
            return self._high_score
        payload = cast(dict[object, object], raw_payload)

        raw_high = payload.get("high_score", 0)
        if not isinstance(raw_high, bool) and isinstance(raw_high, int):
            self._high_score = max(0, raw_high)

        raw_entries = payload.get("entries", [])
        if isinstance(raw_entries, list):
            entries_list = cast(list[object], raw_entries)
            parsed = [
                entry
                for item in entries_list
                if (entry := _parse_entry(item)) is not None
            ]
            parsed.sort(key=lambda item: item.score, reverse=True)
            self._entries = parsed[: self.max_entries]
            if self._entries:
                self._high_score = max(self._high_score, self._entries[0].score)

        return self._high_score

    def save(self) -> None:
        """Persist the current high score and top entries to disk."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "high_score": self._high_score,
            "entries": [entry.to_dict() for entry in self._entries],
        }
        self.path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    def get_high_score(self, mode: str | None = None) -> int:
        """Return the highest score overall or filtered by game mode."""
        if mode is None:
            return self._high_score
        matching = [entry.score for entry in self._entries if entry.mode == mode]
        return max(matching, default=0)

    def get_scores(
        self, limit: int | None = None, mode: str | None = None
    ) -> list[LeaderboardEntry]:
        """Return leaderboard entries sorted descending, optionally filtered."""
        filtered = (
            self._entries
            if mode is None
            else [entry for entry in self._entries if entry.mode == mode]
        )
        if limit is not None:
            return list(filtered[: max(0, limit)])
        return list(filtered)

    def record_score(self, score: int, mode: str = "human") -> bool:
        """Record a finished score, persist changes, and return if it is a new best."""
        if score < 0:
            raise ValueError("score must be non-negative.")

        is_new_best = score > self._high_score
        if score == 0:
            return False

        timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        entry = LeaderboardEntry(score=score, mode=mode, timestamp=timestamp)
        self._entries.append(entry)
        self._entries.sort(key=lambda item: item.score, reverse=True)
        self._entries = self._entries[: self.max_entries]
        if is_new_best:
            self._high_score = score
        self.save()
        return is_new_best

    def clear(self) -> None:
        """Reset all leaderboard entries and high score, then persist."""
        self._high_score = 0
        self._entries = []
        self.save()
