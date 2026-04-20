"""
Example: Monitoring a RAG pipeline running on a REMOTE server.

Scenario: Your RAG pipeline runs on a GPU server (e.g., 192.168.1.100),
and you want to monitor it from the eval dashboard.

There are 3 deployment options:
"""

# ══════════════════════════════════════════════════════════════
# OPTION A: Dashboard runs locally, RAG is remote
#           RAG server pushes data to your local machine
# ══════════════════════════════════════════════════════════════
#
# 1. Start dashboard on your machine:
#      docker compose up -d
#
# 2. Expose your dashboard (pick one):
#      a) If same network: RAG server can reach your IP directly
#      b) If not: use ngrok/cloudflared tunnel:
#           ngrok http 8000
#           → gives you https://abc123.ngrok.io
#
# 3. On the REMOTE RAG server, install the SDK:
#      pip install httpx
#      Copy sdk/client.py to the remote server
#
# 4. In your remote RAG code:

from sdk.client import RAGEvalClient

client = RAGEvalClient(
    base_url="http://YOUR_LOCAL_IP:8000",  # or ngrok URL
    api_key="your-secret-key",             # set RAGEVAL_API_KEY in your .env
)

# Now every RAG call gets logged to your local dashboard


# ══════════════════════════════════════════════════════════════
# OPTION B: Dashboard runs ON the remote server alongside RAG
#           (recommended for production)
# ══════════════════════════════════════════════════════════════
#
# 1. On the remote server:
#      git clone <your-repo> && cd RAG_eval
#      cp .env.example .env
#      # Edit .env: set RAGEVAL_API_KEY=your-secret-key
#      docker compose up -d
#
# 2. In your RAG code on the SAME server:

client_local = RAGEvalClient(
    base_url="http://localhost:8000",  # same machine, no network issues
    api_key="your-secret-key",
)

# 3. Access dashboard from your browser:
#      http://REMOTE_SERVER_IP:5173
#
# 4. If server has no public IP, SSH tunnel:
#      ssh -L 5173:localhost:5173 -L 8000:localhost:8000 user@remote-server
#      → then open http://localhost:5173 in your browser


# ══════════════════════════════════════════════════════════════
# OPTION C: Dashboard on cloud, RAG anywhere
#           Deploy dashboard to a VPS/cloud, RAG pushes from anywhere
# ══════════════════════════════════════════════════════════════
#
# 1. Deploy on any VPS (DigitalOcean, AWS EC2, etc.):
#      docker compose up -d
#
# 2. Set in .env:
#      RAGEVAL_API_KEY=strong-random-key-here
#      RAGEVAL_CORS_ORIGINS=["*"]
#
# 3. From ANY RAG server (local, cloud, GPU cluster):

client_cloud = RAGEvalClient(
    base_url="https://rageval.your-domain.com",
    api_key="strong-random-key-here",
)


# ══════════════════════════════════════════════════════════════
# Full remote integration example
# ══════════════════════════════════════════════════════════════

@client.trace(model_name="qwen-2.5-72b", retriever_name="dense-e5")
def remote_rag_pipeline(query: str) -> dict:
    """This runs on your GPU server — results are sent to dashboard."""
    # Your actual retrieval
    docs = my_retriever.search(query, top_k=5)

    # Your actual LLM call
    context = "\n".join(d.text for d in docs)
    answer = my_llm.generate(f"Context: {context}\nQuestion: {query}\nAnswer:")

    return {
        "retrieved_documents": [
            {"content": d.text, "source": d.source, "score": d.score}
            for d in docs
        ],
        "context": context,
        "generated_answer": answer,
    }


# Every call automatically logs to dashboard, wherever it is
# remote_rag_pipeline("How does attention work in transformers?")
