"""
memory/vector_store.py — ChromaDB vector store for skills and job descriptions.
Uses ChromaDB's built-in DefaultEmbeddingFunction (no PyTorch / sentence-transformers needed).
"""

import json
import logging
import chromadb
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from config import SKILLS, VECTOR_DB_PATH

logger = logging.getLogger(__name__)

# DefaultEmbeddingFunction ships with chromadb — zero extra dependencies
_embedder = DefaultEmbeddingFunction()


def get_client() -> chromadb.PersistentClient:
    return chromadb.PersistentClient(path=VECTOR_DB_PATH)


def init_skills_collection():
    """
    Populate ChromaDB with your skills profile.
    Run once at startup — skips if already populated.
    """
    client = get_client()
    collection = client.get_or_create_collection(
        name="skills",
        embedding_function=_embedder
    )

    # Check if already populated
    if collection.count() > 0:
        logger.info(f"Skills collection already has {collection.count()} entries.")
        return collection

    # Build skill documents
    documents = []
    ids = []
    metadatas = []

    for category, data in SKILLS.items():
        skills_text = json.dumps(data, indent=2)
        documents.append(f"{category} skills: {skills_text}")
        ids.append(f"skill_{category}")
        metadatas.append({"category": category})

    collection.add(documents=documents, ids=ids, metadatas=metadatas)
    logger.info(f"Skills loaded into ChromaDB: {len(documents)} categories.")
    return collection


def find_relevant_skills(job_description: str, n_results: int = 3) -> list[dict]:
    """
    Find the most relevant skill categories for a given job description.
    Returns list of {category, skills_text, distance} dicts.
    """
    client = get_client()
    try:
        collection = client.get_collection(
            name="skills",
            embedding_function=_embedder
        )
    except Exception:
        logger.warning("Skills collection not found. Initializing...")
        collection = init_skills_collection()

    results = collection.query(
        query_texts=[job_description[:1000]],
        n_results=min(n_results, collection.count())
    )

    matched = []
    for i, doc in enumerate(results["documents"][0]):
        matched.append({
            "category": results["metadatas"][0][i]["category"],
            "skills_text": doc,
            "distance": results["distances"][0][i]
        })

    return matched


def store_job_embedding(job_id: str, job: dict):
    """
    Store a job description embedding for later similarity searches.
    Useful for finding duplicate or very similar job postings.
    """
    client = get_client()
    collection = client.get_or_create_collection(
        name="jobs",
        embedding_function=_embedder
    )

    try:
        collection.add(
            documents=[job.get("description", "")[:500]],
            ids=[job_id],
            metadatas=[{
                "title": job.get("title", ""),
                "company": job.get("company", ""),
                "url": job.get("url", "")
            }]
        )
    except Exception as e:
        # Duplicate ID — already stored
        logger.debug(f"Job embedding already exists for {job_id}: {e}")