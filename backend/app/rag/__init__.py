"""
RAG (Retrieval-Augmented Generation) over the user's mailbox.

Pipeline:
  emails / sent emails / PDF attachments
    -> chunking.py   split into ~700-character chunks with a context header
    -> embeddings.py turn each chunk into a vector (runs on this machine)
    -> index.py      store text + vector in SQLite (table rag_chunks)
  question
    -> retriever.py  hybrid search: BM25 keywords + vector similarity,
                     merged with reciprocal rank fusion, then reranked
    -> answer.py     LLM answers ONLY from the retrieved chunks, citing [1], [2]...
    -> evaluation.py measures how often the right email is retrieved
"""
