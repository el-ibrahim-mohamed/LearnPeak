import streamlit as st
from config import EMBEDDING_VECTOR_SIZE
from services.rag.embedding_service import EmbeddingService
from services.rag.qdrant_service import QdrantService
from services.rag.rag_service import RagService

# ==========================================
# RAG & VECTOR SERVICES
# ==========================================


@st.cache_resource(show_spinner=False)
def get_qdrant_service() -> QdrantService:
    return QdrantService(
        url=st.secrets["qdrant"]["URL"],
        api_key=st.secrets["qdrant"]["API_KEY"],
        vector_size=EMBEDDING_VECTOR_SIZE,
    )


@st.cache_resource(show_spinner=False)
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()


@st.cache_resource(show_spinner=False)
def get_rag_service(
    with_embeddings: bool = True,
) -> RagService:
    qdrant = get_qdrant_service()
    embedder = get_embedding_service() if with_embeddings else None
    return RagService(
        qdrant_service=qdrant,
        embedding_service=embedder,
        gemini_client=st.session_state["client"],
        root_ref=st.session_state.get("root_ref"),
    )
