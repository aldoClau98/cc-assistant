from __future__ import annotations

from collections import deque
from typing import Deque, Dict, List


class ConversationMemory:
    def __init__(self, max_items: int = 3) -> None:
        self._items: Deque[Dict[str, str]] = deque(maxlen=max_items)

    def add(self, user_text: str, assistant_text: str) -> None:
        self._items.append(
            {
                "user": user_text.strip(),
                "assistant": assistant_text.strip(),
            }
        )

    def get_recent(self) -> List[Dict[str, str]]:
        return list(self._items)

    def clear(self) -> None:
        self._items.clear()
