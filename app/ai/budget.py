"""What the models may cost. Past a limit the rules and templates answer, for nothing.

The webhook is public by the brief's design, so anybody can send it messages. A limit
never refuses a customer: it only stops paying for the reply. The day's spend is read
back from the audit at start-up, so a restart does not reset it.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone

from app.config import get_settings

DHAKA = timezone(timedelta(hours=6))
UNSEEN_CALL_USD = 0.005  # a call that timed out may still be billed


class Budget:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._day = ""
        self._spent = 0.0
        self._recent: dict[str, deque[float]] = {}

    def start(self, spent_today: float) -> None:
        with self._lock:
            self._day, self._spent = self._today(), spent_today

    def refusal(self, sender: str) -> str:
        """Why no model may be asked for this sender now, or '' when one may."""
        settings, now = get_settings(), time.monotonic()
        with self._lock:
            if self._day != self._today():
                self._day, self._spent = self._today(), 0.0
                self._recent.clear()
            if self._spent >= settings.model_daily_budget_usd:
                return "daily_budget"
            recent = self._recent.setdefault(sender, deque())
            while recent and recent[0] < now - 60:
                recent.popleft()
            if len(recent) >= settings.model_calls_per_sender_minute:
                return "sender_limit"
            recent.append(now)
            return ""

    def spend(self, usd: float) -> None:
        with self._lock:
            self._spent += usd

    @staticmethod
    def _today() -> str:
        return datetime.now(DHAKA).date().isoformat()


budget = Budget()
