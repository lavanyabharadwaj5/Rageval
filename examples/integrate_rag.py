"""
Example: How to connect YOUR RAG pipeline to the eval dashboard.

The dashboard doesn't auto-discover your RAG system.
YOUR RAG code must send data to the dashboard via the SDK or API.

There are 3 ways to integrate:
"""

from sdk.client import RAGEvalClient

# ──────────────────────────────────────────────
# STEP 0: Connect to the dashboard
# ──────────────────────────────────────────────
client = RAGEvalClient(base_url="http://localhost:8000", auto_evaluate=True)

# Check connection
if client.health_check():
    print("Dashboard is running!")
else:
    print("Dashboard is not reachable. Start it first.")


# ══════════════════════════════════════════════
# METHOD 1: Manual logging (works with any RAG)
# ══════════════════════════════════════════════
def your_existing_rag_pipeline(query: str):
    """Your existing RAG code — doesn't matter how it works."""
    # ... your retriever logic ...
    docs = [
        {"content": "Python is a programming language.", "source": "wiki.txt", "score": 0.95},
        {"content": "Python was created by Guido van Rossum.", "source": "history.txt", "score": 0.82},
    ]

    # ... your LLM call ...
    context = " ".join(d["content"] for d in docs)
    answer = "Python is a programming language created by Guido van Rossum."

    return docs, context, answer


# After your RAG runs, log the results:
query = "What is Python?"
docs, context, answer = your_existing_rag_pipeline(query)

client.log(
    query=query,
    retrieved_documents=docs,
    context=context,
    generated_answer=answer,
    model_name="qwen-2.5-72b",       # which LLM you used
    retriever_name="dense-e5",         # which retriever you used
    latency_ms=350,                    # how long it took
    ground_truth="Python is a high-level programming language created by Guido van Rossum.",  # optional
)


# ══════════════════════════════════════════════
# METHOD 2: Decorator (auto-captures everything)
# ══════════════════════════════════════════════
@client.trace(model_name="llama-3.1-70b", retriever_name="bm25")
def my_rag(query: str) -> dict:
    """Your RAG function — just return a dict with the right keys."""
    # ... your retrieval + generation logic ...
    return {
        "retrieved_documents": [
            {"content": "RAG reduces hallucination.", "source": "paper.pdf", "score": 0.91}
        ],
        "context": "RAG reduces hallucination.",
        "generated_answer": "RAG helps reduce hallucination by grounding answers in retrieved documents.",
        # "ground_truth": "optional",  # include if you have it
    }


# Just call it normally — logging happens automatically
result = my_rag("How does RAG reduce hallucination?")


# ══════════════════════════════════════════════
# METHOD 3: Direct HTTP (no SDK needed)
# ══════════════════════════════════════════════
import httpx

httpx.post("http://localhost:8000/api/v1/log", json={
    "query": "What is machine learning?",
    "retrieved_documents": [
        {"content": "ML is a subset of AI...", "source": "ml_intro.pdf", "score": 0.88}
    ],
    "context": "ML is a subset of AI...",
    "generated_answer": "Machine learning is a subset of artificial intelligence.",
    "model_name": "mistral-large",
    "retriever_name": "hybrid-rrf",
    "latency_ms": 200,
})


# ══════════════════════════════════════════════
# METHOD 4: LangChain integration
# ══════════════════════════════════════════════
# from sdk.client import RAGEvalLangChainCallback
# from langchain.chains import RetrievalQA
#
# callback = RAGEvalLangChainCallback(client, retriever_name="faiss")
# qa = RetrievalQA.from_chain_type(llm=llm, retriever=retriever, callbacks=[callback])
# qa.run("What is RAG?")  # <-- auto-logged to dashboard
