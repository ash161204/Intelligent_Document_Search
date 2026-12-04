"""Optional second-stage re-ranking with a cross-encoder (reads query + document together)."""

from __future__ import annotations

import logging
import threading

from app import config

logger = logging.getLogger(__name__)


class CrossEncoderReranker:
    def __init__(self, model_name: str = config.RERANK_MODEL) -> None:
        self.model_name = model_name
        self.model = None
        self.error: str | None = None
        self._lock = threading.Lock()

    def load(self) -> bool:
        with self._lock:
            if self.model is None and self.error is None:
                try:
                    from sentence_transformers import CrossEncoder

                    self.model = CrossEncoder(self.model_name, device="cpu")
                except Exception as e:  # noqa: BLE001
                    self.error = f"{type(e).__name__}: {e}"
                    logger.warning("re-ranker unavailable: %s", self.error)
        return self.model is not None

    def scores(self, query: str, passages: list[str]) -> list[float] | None:
        if not passages or not self.load():
            return None
        return [float(s) for s in self.model.predict([[query, p] for p in passages], show_progress_bar=False)]
