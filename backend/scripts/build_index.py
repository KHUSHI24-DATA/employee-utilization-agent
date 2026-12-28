"""Embeds the planning guides. Run after changing them: uv run python -m scripts.build_index"""

import asyncio

from app.config import get_settings
from app.google_client import create_client
from app.knowledge.chunker import load_chunks
from app.knowledge.embedder import GeminiEmbedder
from app.knowledge.index import load_vectors, save_index


async def main() -> None:
    settings = get_settings()
    chunks = load_chunks(settings.docs_dir)
    embedder = GeminiEmbedder(create_client(settings), settings.embedding_model, settings.embedding_dimensions)
    path = settings.data_dir / "knowledge.sqlite"
    if load_vectors(path, chunks, embedder.name) is not None:
        print(f"Index is up to date: {len(chunks)} sections")
        return
    vectors = await embedder.embed_documents([chunk.embedding_text for chunk in chunks])
    save_index(path, chunks, vectors, embedder.name)
    print(f"Indexed {len(chunks)} sections with {embedder.name}")


if __name__ == "__main__":
    asyncio.run(main())
