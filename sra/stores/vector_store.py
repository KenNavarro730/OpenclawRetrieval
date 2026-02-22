"""ChromaDB vector store wrapper for SRA semantic retrieval."""

from __future__ import annotations

from pathlib import Path
from typing import Any


class VectorStore:
    def __init__(self, persist_directory: str):
        """
        Initialize ChromaDB PersistentClient.
        Uses sentence-transformers all-MiniLM-L6-v2 by default (local, no API).
        """
        try:
            import chromadb
            from chromadb.utils import embedding_functions
        except ImportError as exc:  # pragma: no cover - environment-specific
            raise RuntimeError("chromadb is required for VectorStore") from exc

        self.persist_directory = Path(persist_directory).expanduser()
        self.persist_directory.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(self.persist_directory))
        self._embedding_function = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2"
        )

    def get_or_create_collection(self, name: str, hnsw_m: int = 16, hnsw_ef_construction: int = 200):
        """Create collection with optimized HNSW params."""
        return self._client.get_or_create_collection(
            name=name,
            embedding_function=self._embedding_function,
            metadata={
                "hnsw:space": "cosine",
                "hnsw:M": int(hnsw_m),
                "hnsw:construction_ef": int(hnsw_ef_construction),
            },
        )

    def bulk_insert(
        self,
        collection_name: str,
        documents: list[str],
        metadatas: list[dict],
        ids: list[str],
        batch_size: int = 500,
    ) -> int:
        """
        Batch insert with progress logging.
        Each document's metadata MUST contain 'source_id' (primary key linking
        back to the structured store).
        """
        if not (len(documents) == len(metadatas) == len(ids)):
            raise ValueError("documents, metadatas, and ids must have equal lengths")
        if any("source_id" not in md for md in metadatas):
            raise ValueError("Each metadata entry must contain 'source_id'")

        collection = self.get_or_create_collection(collection_name)
        inserted = 0
        total = len(ids)

        for start in range(0, total, batch_size):
            end = min(start + batch_size, total)
            collection.upsert(
                ids=[str(v) for v in ids[start:end]],
                documents=[str(v) for v in documents[start:end]],
                metadatas=metadatas[start:end],
            )
            inserted += end - start
            print(f"[vector-store] {collection_name}: inserted {inserted}/{total}")

        return inserted

    def search(self, collection_name: str, query: str, n_results: int = 10, where: dict = None) -> list[dict]:
        """
        Semantic similarity search. Returns list of:
        {id, document, metadata, distance}
        Lower distance = more similar.
        """
        collection = self.get_or_create_collection(collection_name)
        result = collection.query(query_texts=[query], n_results=n_results, where=where)

        ids = result.get("ids", [[]])[0]
        docs = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]

        output: list[dict] = []
        for idx, item_id in enumerate(ids):
            output.append(
                {
                    "id": item_id,
                    "document": docs[idx] if idx < len(docs) else None,
                    "metadata": metadatas[idx] if idx < len(metadatas) else {},
                    "distance": float(distances[idx]) if idx < len(distances) and distances[idx] is not None else None,
                }
            )
        return output

    def find_similar(self, collection_name: str, doc_id: str, n_results: int = 10) -> list[dict]:
        """Find documents similar to an existing document by ID."""
        collection = self.get_or_create_collection(collection_name)
        fetched = collection.get(ids=[str(doc_id)], include=["embeddings"])
        embeddings = fetched.get("embeddings") or []
        if not embeddings:
            return []

        result = collection.query(query_embeddings=[embeddings[0]], n_results=max(n_results + 1, 2))
        ids = result.get("ids", [[]])[0]
        docs = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]

        output: list[dict] = []
        for idx, item_id in enumerate(ids):
            if str(item_id) == str(doc_id):
                continue
            output.append(
                {
                    "id": item_id,
                    "document": docs[idx] if idx < len(docs) else None,
                    "metadata": metadatas[idx] if idx < len(metadatas) else {},
                    "distance": float(distances[idx]) if idx < len(distances) and distances[idx] is not None else None,
                }
            )
            if len(output) >= n_results:
                break
        return output

    def list_collections(self) -> list[dict]:
        """List all collections with document counts."""
        collections = self._client.list_collections()
        output: list[dict] = []
        for collection in collections:
            try:
                count = int(collection.count())
            except Exception:  # pragma: no cover - backend/runtime dependent
                count = -1
            output.append({"name": collection.name, "count": count})
        output.sort(key=lambda item: item["name"])
        return output

    # Compatibility aliases used by existing scripts.
    def upsert(
        self,
        collection_name: str,
        ids: list[str],
        documents: list[str],
        metadatas: list[dict] | None = None,
    ) -> int:
        if metadatas is None:
            metadatas = [{"source_id": str(v)} for v in ids]
        return self.bulk_insert(
            collection_name=collection_name,
            documents=documents,
            metadatas=metadatas,
            ids=ids,
            batch_size=500,
        )

    def query(self, collection_name: str, query_text: str, top_k: int = 5) -> dict[str, Any]:
        rows = self.search(collection_name=collection_name, query=query_text, n_results=top_k)
        return {
            "ids": [[row["id"] for row in rows]],
            "documents": [[row["document"] for row in rows]],
            "metadatas": [[row["metadata"] for row in rows]],
            "distances": [[row["distance"] for row in rows]],
        }
