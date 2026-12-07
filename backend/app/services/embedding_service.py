"""Semantic embedding and FAISS vector index service using SentenceTransformers."""

from __future__ import annotations

import hashlib
import logging
import threading
from typing import Dict, List, Optional, Tuple

import faiss
import numpy as np
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import get_settings
from app.models.memory import MemoryRecord

logger = logging.getLogger(__name__)


def memory_to_text(memory: MemoryRecord) -> str:
    """Convert a structured MemoryRecord into a rich semantic text representation."""
    parts = [
        f"{memory.entity} {memory.relationship.replace('_', ' ')} {memory.value}",
        f"attribute {memory.attribute.replace('_', ' ')}",
        f"context {memory.context}",
        f"status {memory.status.value}",
    ]
    if memory.valid_from:
        parts.append(f"from {memory.valid_from}")
    if memory.valid_to:
        parts.append(f"to {memory.valid_to}")
    return " | ".join(parts)


class EmbeddingService:
    """Manages SentenceTransformer embeddings and per-workspace FAISS indexes."""

    DEFAULT_DIM = 384

    def __init__(self) -> None:
        self._model = None
        self._model_failed = False
        self._lock = threading.RLock()
        self._indexes: Dict[str, faiss.IndexFlatIP] = {}
        self._id_maps: Dict[str, List[str]] = {}

    def _load_model(self):
        if self._model is not None or self._model_failed:
            return self._model
        with self._lock:
            if self._model is not None or self._model_failed:
                return self._model
            model_name = get_settings().embedding_model
            try:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(model_name)
                logger.info("Loaded SentenceTransformer model '%s'", model_name)
            except Exception as exc:
                self._model_failed = True
                logger.warning(
                    "SentenceTransformer '%s' unavailable (%s); using deterministic hashed n-gram embeddings.",
                    model_name,
                    exc,
                )
        return self._model

    def _hashed_embedding(self, text: str) -> np.ndarray:
        """Deterministic normalized 384-d n-gram projection when HF model cannot load."""
        vec = np.zeros(self.DEFAULT_DIM, dtype=np.float32)
        normalized = text.lower().strip()
        tokens = normalized.split()
        shingles = tokens + [normalized[i : i + 3] for i in range(max(0, len(normalized) - 2))]
        if not shingles:
            shingles = ["empty"]
        for gram in shingles:
            digest = hashlib.blake2b(gram.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.DEFAULT_DIM
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign
        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return vec

    def embed_texts(self, texts: List[str]) -> np.ndarray:
        """Encode texts into L2-normalized float32 embeddings."""
        if not texts:
            return np.zeros((0, self.DEFAULT_DIM), dtype=np.float32)

        model = self._load_model()
        if model is not None:
            vectors = model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
            return np.asarray(vectors, dtype=np.float32)

        stacked = np.vstack([self._hashed_embedding(t) for t in texts])
        return stacked.astype(np.float32)

    @property
    def backend_name(self) -> str:
        """Report whether SentenceTransformer or hashed n-gram fallback is active."""
        self._load_model()
        return "sentence_transformers+faiss" if self._model is not None else "hashed_ngram+faiss"

    async def sync_workspace(self, db: AsyncIOMotorDatabase, workspace_id: str) -> None:
        """Rebuild FAISS index for a workspace directly from MongoDB memories."""
        cursor = db.memories.find({"workspace_id": workspace_id}, {"_id": 0})
        docs = await cursor.to_list(length=5000)
        records = [MemoryRecord.model_validate(d) for d in docs]

        texts = [memory_to_text(rec) for rec in records] if records else []
        vectors = self.embed_texts(texts) if records else None

        with self._lock:
            if not records or vectors is None:
                self._indexes[workspace_id] = faiss.IndexFlatIP(self.DEFAULT_DIM)
                self._id_maps[workspace_id] = []
                return

            dim = vectors.shape[1]
            index = faiss.IndexFlatIP(dim)
            index.add(vectors)
            self._indexes[workspace_id] = index
            self._id_maps[workspace_id] = [rec.memory_id for rec in records]

    async def search(
        self,
        db: AsyncIOMotorDatabase,
        workspace_id: str,
        query: str,
        top_k: int = 10,
    ) -> List[Tuple[str, float]]:
        """Search workspace memories by cosine similarity via FAISS."""
        await self.sync_workspace(db, workspace_id)

        with self._lock:
            index = self._indexes.get(workspace_id)
            id_map = self._id_maps.get(workspace_id, [])
            if index is None or index.ntotal == 0:
                return []

            query_vec = self.embed_texts([query])
            k = min(top_k, index.ntotal)
            scores, indices = index.search(query_vec, k)
            results: List[Tuple[str, float]] = []
            for score, idx in zip(scores[0], indices[0]):
                if 0 <= idx < len(id_map):
                    results.append((id_map[idx], float(score)))
            return results


embedding_service = EmbeddingService()
