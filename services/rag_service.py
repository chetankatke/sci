import logging
import asyncio
from typing import List, Optional, Dict, Any
import chromadb
from src.services.ai_service import AIService
from src.models.judgement import SearchResult

logger = logging.getLogger(__name__)

class RAGService:
    def __init__(self, ai_service: AIService, persist_path: str = "rag_db"):
        self.ai_service = ai_service
        self.persist_path = persist_path
        self.client = chromadb.PersistentClient(path=persist_path)
        self.collection = self.client.get_or_create_collection(name="judgments")

    async def add_judgment(self, doc_id: str, text: str, metadata: Dict[str, Any]) -> bool:
        """Generates embedding and stores judgment in ChromaDB."""
        embedding = await self.ai_service.get_embedding(text)
        if not embedding:
            logger.error(f"Failed to generate embedding for document {doc_id}")
            return False

        try:
            # ChromaDB upsert is synchronous, but we can run it in executor if needed
            # For simplicity, we'll call it directly since it's local I/O
            self.collection.upsert(
                ids=[doc_id],
                documents=[text],
                metadatas=[metadata],
                embeddings=[embedding]
            )
            return True
        except Exception as e:
            logger.error(f"Error adding judgment to ChromaDB: {e}")
            return False

    def exists(self, doc_id: str) -> bool:
        """Checks if a document ID already exists in the index."""
        results = self.collection.get(ids=[doc_id])
        return len(results['ids']) > 0

    async def search(self, query: str, n_results: int = 5) -> List[SearchResult]:
        """Semantic search for judgments."""
        query_embedding = await self.ai_service.get_embedding(query)
        if not query_embedding:
            return []

        try:
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=n_results
            )
            
            parsed = []
            if results['ids']:
                for i in range(len(results['ids'][0])):
                    parsed.append(SearchResult(
                        id=results['ids'][0][i],
                        metadata=results['metadatas'][0][i],
                        snippet=results['documents'][0][i][:200] + "...",
                        full_text=results['documents'][0][i]
                    ))
            return parsed
        except Exception as e:
            logger.error(f"Error searching ChromaDB: {e}")
            return []

    async def ask_question(self, question: str) -> str:
        """Performs RAG: Search -> Augment -> Generate Answer."""
        results = await self.search(question, n_results=5)
        if not results:
            return "No relevant documents found in the library to answer this question."

        context_text = ""
        for res in results:
            context_text += f"\n--- Document ID: {res.id} ---\n{res.full_text}\n\n"
        
        prompt = f"""You are a legal research assistant. Answer the user's question based strictly on the provided context from the judgment library.
        
        Context:
        {context_text}
        
        User Question: {question}
        
        Answer:"""

        return await self.ai_service.generate_content(prompt)
