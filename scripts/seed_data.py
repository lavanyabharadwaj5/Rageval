"""Seed script - generates sample RAG interactions for testing."""

import asyncio
import random

import httpx

BASE_URL = "http://localhost:8000/api/v1"

MODELS = ["qwen-2.5-72b", "llama-3.1-70b", "mistral-large", "gemma-2-27b"]
RETRIEVERS = ["bm25", "dense-e5", "hybrid-rrf", "colbert-v2"]

SAMPLE_QUERIES = [
    {
        "query": "What are the benefits of retrieval-augmented generation?",
        "docs": [
            {"content": "RAG combines retrieval with generation to produce more factual responses. It reduces hallucination by grounding answers in retrieved documents.", "source": "rag_survey.pdf", "score": 0.92},
            {"content": "Benefits include improved factual accuracy, reduced hallucinations, and the ability to cite sources.", "source": "llm_patterns.md", "score": 0.87},
        ],
        "context": "RAG combines retrieval with generation to produce more factual responses. It reduces hallucination by grounding answers in retrieved documents. Benefits include improved factual accuracy, reduced hallucinations, and the ability to cite sources.",
        "answer": "The key benefits of RAG include: 1) Improved factual accuracy by grounding responses in retrieved documents, 2) Reduced hallucinations, 3) Ability to cite sources, and 4) Dynamic knowledge updates without retraining.",
        "ground_truth": "RAG benefits include improved factual accuracy, reduced hallucination, source citation capability, and dynamic knowledge updates.",
    },
    {
        "query": "How does vector search work in a RAG pipeline?",
        "docs": [
            {"content": "Vector search converts text to embeddings using models like E5 or BGE, then finds nearest neighbors in vector space using approximate nearest neighbor algorithms.", "source": "vector_db_guide.pdf", "score": 0.89},
            {"content": "Common vector databases include Milvus, Qdrant, and Pinecone. They index embeddings for fast similarity search.", "source": "infra_docs.md", "score": 0.78},
        ],
        "context": "Vector search converts text to embeddings using models like E5 or BGE, then finds nearest neighbors in vector space using approximate nearest neighbor algorithms. Common vector databases include Milvus, Qdrant, and Pinecone.",
        "answer": "Vector search works by converting text into dense embeddings using models like E5 or BGE, then performing approximate nearest neighbor search in vector databases such as Milvus or Qdrant to find the most semantically similar documents.",
        "ground_truth": "Vector search encodes text as embeddings and uses ANN algorithms in vector databases to find semantically similar documents.",
    },
    {
        "query": "What is the difference between sparse and dense retrieval?",
        "docs": [
            {"content": "Sparse retrieval uses term-frequency methods like BM25, counting exact word matches. Dense retrieval uses neural embeddings to capture semantic meaning.", "source": "ir_textbook.pdf", "score": 0.94},
            {"content": "Hybrid retrieval combines both sparse and dense signals, often using reciprocal rank fusion.", "source": "search_patterns.md", "score": 0.72},
        ],
        "context": "Sparse retrieval uses term-frequency methods like BM25, counting exact word matches. Dense retrieval uses neural embeddings to capture semantic meaning. Hybrid retrieval combines both.",
        "answer": "Sparse retrieval (like BM25) relies on exact word matching and term frequency statistics. Dense retrieval uses neural embeddings to capture semantic similarity. Hybrid approaches combine both for better results.",
        "ground_truth": "Sparse retrieval uses term matching (BM25), dense retrieval uses semantic embeddings, and hybrid combines both approaches.",
    },
    {
        "query": "How do you evaluate a RAG system?",
        "docs": [
            {"content": "RAG evaluation metrics include faithfulness, answer relevance, and context relevance. The RAGAS framework provides automated evaluation.", "source": "ragas_docs.md", "score": 0.91},
        ],
        "context": "RAG evaluation metrics include faithfulness, answer relevance, and context relevance. The RAGAS framework provides automated evaluation.",
        "answer": "RAG systems are evaluated using metrics like faithfulness (does the answer match the context), answer relevance (does it address the query), and context relevance (are retrieved docs useful). Tools like RAGAS automate this.",
        "ground_truth": "RAG evaluation uses faithfulness, answer relevance, and context relevance metrics, automatable with frameworks like RAGAS.",
    },
    {
        "query": "What causes hallucination in LLMs?",
        "docs": [
            {"content": "LLM hallucinations can be caused by training data gaps, over-reliance on parametric memory, and lack of grounding in factual sources.", "source": "hallucination_study.pdf", "score": 0.85},
            {"content": "Temperature settings and decoding strategies also affect hallucination rates.", "source": "llm_config.md", "score": 0.68},
        ],
        "context": "LLM hallucinations can be caused by training data gaps, over-reliance on parametric memory, and lack of grounding. Temperature and decoding strategies also play a role.",
        "answer": "The capital of France is Paris, and it was founded in the 3rd century BC by a Celtic people called the Parisii.",
        "ground_truth": "LLM hallucinations are caused by training data gaps, parametric memory over-reliance, and lack of factual grounding.",
    },
]


async def seed():
    async with httpx.AsyncClient(timeout=30) as client:
        interaction_ids = []

        for i in range(60):
            sample = random.choice(SAMPLE_QUERIES)
            model = random.choice(MODELS)
            retriever = random.choice(RETRIEVERS)

            payload = {
                "query": sample["query"],
                "retrieved_documents": sample["docs"],
                "context": sample["context"],
                "generated_answer": sample["answer"],
                "ground_truth": sample.get("ground_truth"),
                "model_name": model,
                "retriever_name": retriever,
                "latency_ms": random.randint(80, 2500),
            }

            resp = await client.post(f"{BASE_URL}/log", json=payload)
            if resp.status_code == 200:
                data = resp.json()
                interaction_ids.append(data["id"])
                print(f"[{i+1}/60] Logged: {model} / {retriever} -> {data['id'][:8]}...")
            else:
                print(f"[{i+1}/60] Error: {resp.status_code}")

        # Evaluate all
        print("\nRunning batch evaluation...")
        resp = await client.post(
            f"{BASE_URL}/evaluate/batch",
            json={"interaction_ids": interaction_ids},
            timeout=120,
        )
        if resp.status_code == 200:
            result = resp.json()
            print(f"Evaluated: {result['evaluated']}, Errors: {len(result.get('errors', []))}")
        else:
            print(f"Batch eval error: {resp.status_code}")

        # Create sample alert rules
        print("\nCreating alert rules...")
        alerts = [
            {"name": "Low Faithfulness", "metric": "faithfulness", "operator": "lt", "threshold": 0.7, "window_minutes": 60},
            {"name": "Low Overall Score", "metric": "overall_score", "operator": "lt", "threshold": 0.5, "window_minutes": 60},
        ]
        for alert in alerts:
            resp = await client.post(f"{BASE_URL}/alerts/rules", json=alert)
            print(f"  Alert rule: {alert['name']} -> {resp.status_code}")

    print("\nDone! Visit http://localhost:5173 to view the dashboard.")


if __name__ == "__main__":
    asyncio.run(seed())
