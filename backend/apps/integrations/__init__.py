"""Boundaries around external providers (embeddings, language models).

Keeping these adapters in one package means the RAG code depends on small
interfaces, not on a vendor SDK. Swapping OpenAI for Groq, Gemini or a local
model is a configuration change rather than a rewrite.
"""
