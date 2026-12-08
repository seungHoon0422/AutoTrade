"""FDR 공급자 (D106): 키 없이 늘 연결. 일봉(kr·us·지수·환율)·목록(kr·us)만."""
from __future__ import annotations

from typing import Mapping

from ..base import DailyFeed, ListingFeed
from .candles import FdrDaily
from .listing import FdrUniverse


class FdrProvider:
    name = "fdr"
    owner = "fdr"

    def __init__(self, daily: FdrDaily | None = None, listing: FdrUniverse | None = None) -> None:
        self._daily = daily or FdrDaily()
        self._listing = listing or FdrUniverse()

    def connected(self) -> bool:
        return True

    def feeds(self) -> Mapping[type, tuple[object, frozenset[str]]]:
        return {
            DailyFeed: (self._daily, frozenset({"kr", "us", "kr_index", "us_index", "fx"})),
            ListingFeed: (self._listing, frozenset({"kr", "us"})),
        }
