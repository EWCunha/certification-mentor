from logging import Logger
from typing import Union
from openai import OpenAI
from psycopg import connect
from agent.rag_vector import RAGPgVector
from agent.rag_helper import RAGBase
from config.config import CONFIG
from helper.helpers import db_connection_string


def get_rag(memory_type: str, logger: Logger, **kwargs) -> Union[RAGPgVector, RAGBase]:
    if memory_type == "runtime":
        from minsearch import Index

        logger.debug("Initializing index")
        if kwargs.get("index", None) is None:
            index = Index(
                text_fields=["title", "text"],
                keyword_fields=["cca_f_domain", "enabled"],
            )
            index.fit(kwargs["documents"])
        else:
            index = kwargs["index"]

        logger.debug("Initializing RAG")
        rag = RAGBase(
            index=index,
            llm_client=OpenAI(),
            model=kwargs.get("model", CONFIG.get("model").get("generation")),
        )

    elif memory_type == "persistent":
        from sqlitesearch import TextSearchIndex

        logger.debug("Initializing index")
        if kwargs.get("index", None) is None:
            index = TextSearchIndex(
                text_fields=["title", "text"],
                keyword_fields=["cca_f_domain", "enabled"],
                db_path=CONFIG.get("ingestion").get("memory").get("path"),
            )
        else:
            index = kwargs["index"]

        logger.debug("Initializing RAG")
        rag = RAGBase(
            index=index,
            llm_client=OpenAI(),
            model=kwargs.get("model", CONFIG.get("model").get("generation")),
        )
    elif memory_type == "vector_db":
        logger.debug("Initializing RAG")

        if "embedder" not in kwargs:
            if (
                CONFIG.get("ingestion").get("embedding").get("provider")
                == "huggingface"
            ):
                from sentence_transformers import SentenceTransformer

                embedder = SentenceTransformer(
                    CONFIG.get("ingestion").get("embedding").get("model")
                )
            else:
                embedder = OpenAI()
        else:
            embedder = kwargs["embedder"]

        logger.debug("Connecting to database")
        if "conn" not in kwargs:
            conn = connect(db_connection_string())
        else:
            conn = kwargs["conn"]

        logger.debug("Initializing RAG")
        rag = RAGPgVector(
            embedder=embedder,
            conn=conn,
            llm_client=OpenAI(),
            model=kwargs.get("model", CONFIG.get("model").get("generation")),
        )
    else:
        raise ValueError(f"Invalid memory type: {memory_type}")

    return rag
