"""
RAG Eval SDK — Instrument any RAG pipeline to auto-log to the dashboard.

Usage:
    from sdk.client import RAGEvalClient

    # Local
    client = RAGEvalClient(base_url="http://localhost:8000")

    # Remote server with API key
    client = RAGEvalClient(
        base_url="http://your-server-ip:8000",
        api_key="your-secret-key",
    )

    # Option 1: Manual logging
    client.log(
        query="What is RAG?",
        retrieved_documents=[{"content": "RAG is...", "source": "doc.pdf", "score": 0.9}],
        context="RAG is...",
        generated_answer="RAG stands for...",
        model_name="qwen-2.5",
        retriever_name="bm25",
    )

    # Option 2: Wrap your RAG function (auto-captures latency)
    @client.trace(model_name="qwen-2.5", retriever_name="dense-e5")
    def my_rag_pipeline(query: str) -> dict:
        docs = retriever.search(query)
        context = "\\n".join(d.content for d in docs)
        answer = llm.generate(context + query)
        return {
            "retrieved_documents": [{"content": d.content, "source": d.source, "score": d.score} for d in docs],
            "context": context,
            "generated_answer": answer,
        }

    # Just call it normally — logging happens automatically
    result = my_rag_pipeline("What is RAG?")

    # Option 3: LangChain / LlamaIndex integration
    See RAGEvalLangChainCallback and RAGEvalLlamaIndexCallback below.
"""

import time
import functools
import logging
from typing import Optional, Callable

import httpx

logger = logging.getLogger(__name__)


class RAGEvalClient:
    """Client that sends RAG interaction data to the eval dashboard."""

    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        api_key: Optional[str] = None,
        auto_evaluate: bool = True,
        timeout: int = 30,
    ):
        self.base_url = base_url.rstrip("/")
        self.api = f"{self.base_url}/api/v1"
        self.auto_evaluate = auto_evaluate

        headers = {}
        if api_key:
            headers["X-API-Key"] = api_key

        self._http = httpx.Client(timeout=timeout, headers=headers)

    def health_check(self) -> bool:
        """Check if the dashboard backend is reachable."""
        try:
            resp = self._http.get(f"{self.base_url}/health")
            return resp.status_code == 200
        except Exception:
            return False

    def log(
        self,
        query: str,
        retrieved_documents: list[dict],
        context: str,
        generated_answer: str,
        model_name: str,
        retriever_name: str,
        latency_ms: int = 0,
        ground_truth: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> Optional[str]:
        """
        Log a RAG interaction to the dashboard.

        Returns the interaction ID if successful, None otherwise.
        """
        payload = {
            "query": query,
            "retrieved_documents": retrieved_documents,
            "context": context,
            "generated_answer": generated_answer,
            "model_name": model_name,
            "retriever_name": retriever_name,
            "latency_ms": latency_ms,
            "ground_truth": ground_truth,
            "metadata": metadata,
        }

        try:
            resp = self._http.post(f"{self.api}/log", json=payload)
            resp.raise_for_status()
            data = resp.json()
            interaction_id = data["id"]
            logger.info(f"Logged interaction {interaction_id}")

            # Auto-trigger evaluation
            if self.auto_evaluate:
                self._trigger_eval(interaction_id)

            return interaction_id
        except Exception as e:
            logger.error(f"Failed to log interaction: {e}")
            return None

    def _trigger_eval(self, interaction_id: str):
        """Queue evaluation for an interaction."""
        try:
            self._http.post(
                f"{self.api}/evaluate",
                json={"interaction_id": interaction_id},
            )
        except Exception as e:
            logger.warning(f"Failed to trigger evaluation: {e}")

    def trace(
        self,
        model_name: str,
        retriever_name: str,
        ground_truth: Optional[str] = None,
    ) -> Callable:
        """
        Decorator that wraps a RAG function and auto-logs to the dashboard.

        The wrapped function must:
        - Accept `query: str` as first argument
        - Return a dict with keys: retrieved_documents, context, generated_answer
        """
        def decorator(func):
            @functools.wraps(func)
            def wrapper(query: str, *args, **kwargs):
                start = time.perf_counter()
                result = func(query, *args, **kwargs)
                latency_ms = int((time.perf_counter() - start) * 1000)

                self.log(
                    query=query,
                    retrieved_documents=result.get("retrieved_documents", []),
                    context=result.get("context", ""),
                    generated_answer=result.get("generated_answer", ""),
                    model_name=model_name,
                    retriever_name=retriever_name,
                    latency_ms=latency_ms,
                    ground_truth=ground_truth or result.get("ground_truth"),
                    metadata=result.get("metadata"),
                )
                return result
            return wrapper
        return decorator

    def get_metrics(self, **params) -> dict:
        """Fetch aggregated metrics from the dashboard."""
        resp = self._http.get(f"{self.api}/metrics", params=params)
        resp.raise_for_status()
        return resp.json()

    def get_failures(self, metric: str = "overall_score", threshold: float = 0.5) -> dict:
        """Fetch low-scoring interactions."""
        resp = self._http.get(
            f"{self.api}/metrics/failures",
            params={"metric": metric, "threshold": threshold},
        )
        resp.raise_for_status()
        return resp.json()


class RAGEvalLangChainCallback:
    """
    LangChain callback handler that auto-logs to RAG Eval Dashboard.

    Usage:
        from sdk.client import RAGEvalClient, RAGEvalLangChainCallback

        client = RAGEvalClient()
        callback = RAGEvalLangChainCallback(client, retriever_name="faiss")

        # Use with LangChain RetrievalQA
        qa_chain = RetrievalQA.from_chain_type(
            llm=llm,
            retriever=retriever,
            callbacks=[callback],
        )
    """

    def __init__(self, client: RAGEvalClient, retriever_name: str = "langchain"):
        self.client = client
        self.retriever_name = retriever_name
        self._current_query = None
        self._current_docs = []

    def on_retriever_end(self, documents, **kwargs):
        self._current_docs = [
            {
                "content": doc.page_content,
                "source": doc.metadata.get("source", ""),
                "score": doc.metadata.get("score", 0.0),
                "metadata": doc.metadata,
            }
            for doc in documents
        ]

    def on_chain_start(self, serialized, inputs, **kwargs):
        self._current_query = inputs.get("query") or inputs.get("question", "")

    def on_chain_end(self, outputs, **kwargs):
        answer = outputs.get("result") or outputs.get("output_text", "")
        if self._current_query and answer:
            context = "\n\n".join(d["content"] for d in self._current_docs)
            model_name = kwargs.get("tags", ["langchain-llm"])[0] if kwargs.get("tags") else "langchain-llm"

            self.client.log(
                query=self._current_query,
                retrieved_documents=self._current_docs,
                context=context,
                generated_answer=answer,
                model_name=model_name,
                retriever_name=self.retriever_name,
            )
        self._current_query = None
        self._current_docs = []
