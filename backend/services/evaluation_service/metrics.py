"""
RAG evaluation metrics engine.

Implements RAGAS-equivalent metrics without depending on proprietary APIs.
Uses NLI-based approaches with sentence-transformers for faithfulness,
relevance, and correctness scoring.
"""

import re
from dataclasses import dataclass
from typing import Optional

import numpy as np


@dataclass
class EvalInput:
    query: str
    context: str
    generated_answer: str
    retrieved_documents: list[dict]
    ground_truth: Optional[str] = None


@dataclass
class EvalScores:
    faithfulness: Optional[float]
    answer_relevance: Optional[float]
    context_relevance: Optional[float]
    answer_correctness: Optional[float] = None
    overall_score: Optional[float] = None


class RAGMetricsEngine:
    """
    Computes RAG evaluation metrics.

    Uses lightweight heuristic + embedding-based approaches:
    - Faithfulness: measures overlap between answer claims and context
    - Answer Relevance: measures how well the answer addresses the query
    - Context Relevance: measures how relevant retrieved docs are to query
    - Answer Correctness: measures overlap with ground truth (if available)
    """

    def __init__(self):
        self._model = None

    def _get_model(self):
        """Lazy-load the sentence transformer model."""
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer("all-MiniLM-L6-v2")
        return self._model

    def _cosine_similarity(self, a: np.ndarray, b: np.ndarray) -> float:
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return float(np.dot(a, b) / (norm_a * norm_b))

    def _split_sentences(self, text: str) -> list[str]:
        sentences = re.split(r'(?<=[.!?])\s+', text.strip())
        return [s.strip() for s in sentences if len(s.strip()) > 5]

    def compute_faithfulness(self, answer: str, retrieved_documents: list[dict], context: str = "") -> float:
        """
        Faithfulness: fraction of answer sentences supported by retrieved chunks.
        Per-chunk semantic check (each sentence vs each chunk individually) instead
        of one big context embedding. Threshold lowered to 0.32 (calibrated for
        chat-style answers in MiniLM space).
        """
        model = self._get_model()
        answer_sentences = self._split_sentences(answer)
        if not answer_sentences:
            return 1.0

        # Embed each chunk separately. Fall back to context if no chunks.
        chunk_texts = [d.get("content", "") for d in retrieved_documents if d.get("content")]
        if not chunk_texts and context:
            chunk_texts = [context]
        if not chunk_texts:
            return 0.0

        chunk_embs = [model.encode(c) for c in chunk_texts]

        SUPPORT_THRESHOLD = 0.32
        supported = 0
        for sent in answer_sentences:
            sent_emb = model.encode(sent)
            best_sim = max(self._cosine_similarity(sent_emb, ce) for ce in chunk_embs)
            if best_sim > SUPPORT_THRESHOLD:
                supported += 1

        return supported / len(answer_sentences)

    def compute_answer_relevance(self, query: str, answer: str) -> float:
        """
        Answer Relevance: semantic similarity between query and answer.
        """
        model = self._get_model()
        q_emb = model.encode(query)
        a_emb = model.encode(answer)
        sim = self._cosine_similarity(q_emb, a_emb)
        return max(0.0, min(1.0, sim))

    def compute_context_relevance(self, query: str, retrieved_documents: list[dict]) -> float:
        """
        Context Relevance: average similarity between query and retrieved chunks.
        """
        if not retrieved_documents:
            return 0.0

        model = self._get_model()
        q_emb = model.encode(query)

        scores = []
        for doc in retrieved_documents:
            content = doc.get("content", "")
            if not content:
                continue
            doc_emb = model.encode(content)
            sim = self._cosine_similarity(q_emb, doc_emb)
            scores.append(sim)

        if not scores:
            return 0.0
        return float(np.mean(scores))

    def compute_answer_correctness(self, answer: str, ground_truth: str) -> float:
        """
        Answer Correctness: semantic similarity between answer and ground truth.
        Combines token-level F1 with embedding similarity.
        """
        model = self._get_model()

        # Embedding similarity
        a_emb = model.encode(answer)
        gt_emb = model.encode(ground_truth)
        emb_sim = self._cosine_similarity(a_emb, gt_emb)

        # Token-level F1
        answer_tokens = set(answer.lower().split())
        truth_tokens = set(ground_truth.lower().split())
        if not answer_tokens or not truth_tokens:
            return max(0.0, min(1.0, emb_sim))

        common = answer_tokens & truth_tokens
        precision = len(common) / len(answer_tokens) if answer_tokens else 0
        recall = len(common) / len(truth_tokens) if truth_tokens else 0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0

        # Weighted combination
        return max(0.0, min(1.0, 0.6 * emb_sim + 0.4 * f1))

    @staticmethod
    def is_non_rag_turn(query: str, answer: str) -> bool:
        """
        Detect turns that aren't real RAG queries (greetings, PII collection,
        chitchat, refusals). These shouldn't be scored on faithfulness/relevance
        because there's nothing to retrieve.
        """
        import re
        q = (query or "").strip().lower()
        a = (answer or "").strip().lower()

        if len(q) < 4:  # "hi", "ok", etc.
            return True

        # PII / contact info pattern: name + email or phone
        if re.search(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", q) or re.search(r"\b\d{7,}\b", q):
            return True

        greeting_patterns = [
            r"^(hi|hello|hey|hii|good\s*(morning|afternoon|evening))[\s!.?]*$",
            r"^(thanks|thank you|ok|okay|cool|got it)[\s!.?]*$",
            r"^who is your (father|mother|creator)\??$",
        ]
        if any(re.match(p, q) for p in greeting_patterns):
            return True

        refusal_starts = [
            "i'm sorry, but i can't",
            "i'm sorry, but i don't",
            "i don't have information",
            "i'm a virtual assistant",
            "hi! i'm",
            "hello! i'm",
            "hello, i'm",
            "greetings",
            "thank you,",
            "thanks for",
            "got it",
            "great! thanks",
        ]
        if any(a.startswith(s) for s in refusal_starts) and len(a) < 250:
            return True

        return False

    def evaluate(self, input_data: EvalInput) -> EvalScores:
        """Run all metrics on a single interaction."""
        # Filter A: skip non-RAG turns — return None for all metrics
        if self.is_non_rag_turn(input_data.query, input_data.generated_answer):
            return EvalScores(
                faithfulness=None,
                answer_relevance=None,
                context_relevance=None,
                answer_correctness=None,
                overall_score=None,
            )

        faithfulness = self.compute_faithfulness(
            input_data.generated_answer,
            input_data.retrieved_documents,
            input_data.context,
        )
        answer_relevance = self.compute_answer_relevance(input_data.query, input_data.generated_answer)
        context_relevance = self.compute_context_relevance(
            input_data.query, input_data.retrieved_documents
        )

        answer_correctness = None
        if input_data.ground_truth:
            answer_correctness = self.compute_answer_correctness(
                input_data.generated_answer, input_data.ground_truth
            )

        scores_list = [faithfulness, answer_relevance, context_relevance]
        if answer_correctness is not None:
            scores_list.append(answer_correctness)
        overall = float(np.mean(scores_list))

        return EvalScores(
            faithfulness=round(faithfulness, 4),
            answer_relevance=round(answer_relevance, 4),
            context_relevance=round(context_relevance, 4),
            answer_correctness=round(answer_correctness, 4) if answer_correctness is not None else None,
            overall_score=round(overall, 4),
        )


# Singleton
_engine: Optional[RAGMetricsEngine] = None


def get_metrics_engine() -> RAGMetricsEngine:
    global _engine
    if _engine is None:
        _engine = RAGMetricsEngine()
    return _engine
