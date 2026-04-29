import logging
import asyncio
import time
from pathlib import Path
from typing import List, Optional, Set, Tuple
from google.genai import Client, types
from src.models.ai import AIResponse, Citation

logger = logging.getLogger(__name__)

class NotebookLMService:
    def __init__(self, api_key: str):
        self.client = Client(api_key=api_key)
        self._store_cache = {}

    def _get_or_create_store(self, store_name: str):
        """Gets existing store by name or creates a new one."""
        if store_name in self._store_cache:
            return self._store_cache[store_name]

        try:
            for store in self.client.file_search_stores.list():
                if store.display_name == store_name:
                    logger.info(f"Found existing store: {store.name} ({store_name})")
                    self._store_cache[store_name] = store
                    return store
            
            logger.info(f"Creating new store: {store_name}")
            store = self.client.file_search_stores.create(
                config=types.CreateFileSearchStoreConfig(display_name=store_name)
            )
            self._store_cache[store_name] = store
            return store
        except Exception as e:
            logger.error(f"Error getting/creating store {store_name}: {e}")
            return None

    async def upload_file(self, file_path: str, store_name: str = "SciJudgements_Misc") -> Tuple[bool, str]:
        """Uploads a single file to a specific File Search Store."""
        try:
            path = Path(file_path)
            if not path.exists():
                return False, "File not found"

            store = self._get_or_create_store(store_name)
            if not store:
                return False, f"Could not access store: {store_name}"

            logger.info(f"Uploading {file_path} to {store_name}...")
            
            def do_upload():
                return self.client.file_search_stores.upload_to_file_search_store(
                    file=file_path,
                    file_search_store_name=store.name,
                    config=types.UploadToFileSearchStoreConfig(
                        display_name=path.name
                    )
                )
            
            loop = asyncio.get_running_loop()
            op = await loop.run_in_executor(None, do_upload)
            
            while not op.done:
                await asyncio.sleep(1)
                op = await loop.run_in_executor(None, lambda: self.client.operations.get(op))
                
            return True, f"Uploaded to {store_name}"
        except Exception as e:
            logger.error(f"Upload failed: {e}")
            return False, f"Upload failed: {e}"

    async def list_files_in_store(self, store_name: str) -> Set[str]:
        """Returns a set of display_names of files already in the store."""
        try:
            store = self._get_or_create_store(store_name)
            if not store:
                return set()
            
            def do_list():
                existing_files = set()
                pager = self.client.file_search_stores.documents.list(parent=store.name)
                for doc in pager:
                    if hasattr(doc, 'display_name') and doc.display_name:
                        existing_files.add(doc.display_name)
                    elif hasattr(doc, 'name'):
                        existing_files.add(doc.name)
                return existing_files

            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(None, do_list)
        except Exception as e:
            logger.error(f"Error listing files in {store_name}: {e}")
            return set()

    async def ask_question(self, question: str, store_names: List[str]) -> AIResponse:
        """Asks a question using one or multiple File Search Stores."""
        try:
            target_stores = []
            if not store_names:
                 return AIResponse(text="Please select at least one Year/Store to search.")

            for name in store_names:
                store = self._get_or_create_store(name)
                if store:
                    target_stores.append(store.name)
            
            if not target_stores:
                return AIResponse(text="No valid stores found for the selected years.")

            tool = types.Tool(
                file_search=types.FileSearch(
                    file_search_store_names=target_stores
                )
            )
            
            def do_gen():
                return self.client.models.generate_content(
                    model="gemini-2.0-flash", 
                    contents=question,
                    config=types.GenerateContentConfig(
                        tools=[tool]
                    )
                )
            
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(None, do_gen)
            
            text_parts = []
            if response.candidates and response.candidates[0].content.parts:
                for part in response.candidates[0].content.parts:
                    if part.text:
                        text_parts.append(part.text)
            
            answer = "".join(text_parts) if text_parts else "No text response."
            citations = self._parse_citations(response)
            
            return AIResponse(text=answer, citations=citations)

        except Exception as e:
            logger.error(f"Error during file search: {e}")
            return AIResponse(text=f"Error during file search: {e}")

    def _parse_citations(self, response) -> List[Citation]:
        """Formats grounding metadata into a list of Citations."""
        citations = []
        try:
            candidate = response.candidates[0]
            if not candidate.grounding_metadata:
                return []
            
            chunks = candidate.grounding_metadata.grounding_chunks
            if not chunks:
                return []
            
            for i, chunk in enumerate(chunks):
                title = "Unknown"
                uri = None
                if hasattr(chunk, 'web') and chunk.web:
                    title = chunk.web.title or "Web Source"
                    uri = chunk.web.uri
                elif hasattr(chunk, 'retrieved_context') and chunk.retrieved_context:
                     title = chunk.retrieved_context.title or f"Source {i+1}"
                     uri = chunk.retrieved_context.uri

                citations.append(Citation(source_id=str(i+1), title=title, uri=uri))
        except Exception:
            pass
        return citations
