"""Embedding-based niche relevance scoring using sentence-transformers."""

from __future__ import annotations

import logging
from functools import lru_cache

import numpy as np

logger = logging.getLogger(__name__)

_MODEL_NAME = "all-MiniLM-L6-v2"
_model = None
_niche_embedding: np.ndarray | None = None


def _get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        logger.info("Loading sentence-transformers model '%s'…", _MODEL_NAME)
        _model = SentenceTransformer(_MODEL_NAME)
        logger.info("Model loaded.")
    return _model


def prime_niche_embedding(niche_description: str) -> None:
    """Pre-compute and cache the niche embedding. Call once at startup."""
    global _niche_embedding
    model = _get_model()
    _niche_embedding = model.encode(niche_description, normalize_embeddings=True)
    logger.info("Niche embedding cached for: '%s'", niche_description[:60])


def score_relevance(tweet_text: str) -> float:
    """Return cosine similarity [0, 1] between tweet and user's niche.

    Requires prime_niche_embedding() to have been called first.
    """
    if _niche_embedding is None:
        logger.warning("Niche embedding not primed; returning 0.5 default relevance")
        return 0.5

    model = _get_model()
    tweet_emb = model.encode(tweet_text, normalize_embeddings=True)
    # Cosine similarity of L2-normalised vectors = dot product
    similarity = float(np.dot(_niche_embedding, tweet_emb))
    # Clamp to [0, 1] — cosine can be negative for very dissimilar text
    return max(0.0, min(1.0, similarity))
