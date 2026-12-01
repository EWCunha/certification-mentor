from dataclasses import dataclass
from logging import getLogger
from typing import Union
from agent.rag_vector import RAGPgVector
from agent.rag_helper import RAGBase
from evals.metrics import hit_rate, mrr
from evals.utils import is_hit, get_questions
from ingestion.ingestion import ingest
from helper.utils import get_rag
from config.config import CONFIG
from config.constants import DEFAULT_MAX_RESULTS


@dataclass
class EvalItem:
    question_id: str
    hits: list[int]


def vector_search_eval(
    rag: Union[RAGPgVector, RAGBase], max_results: int = DEFAULT_MAX_RESULTS
) -> dict[str, float]:
    exam_guide_questions, other_questions = get_questions()

    exam_guide_evals = []
    for question in exam_guide_questions:
        results = rag.search(
            question["stem"],
            num_results=max_results,
            filter_dict={
                "cca_f_domain": question["domain"]["cca_f_domain"],
                "enabled": True,
            },
        )
        source_ids = [result["source_id"] for result in results]
        hits = is_hit(source_ids, question["document_source_id"])
        exam_guide_evals.append(EvalItem(question["id"], hits))

    other_evals = []
    for question in other_questions:
        results = rag.search(
            question["stem"],
            num_results=max_results,
            filter_dict={
                "cca_f_domain": question["domain"]["cca_f_domain"],
                "enabled": True,
            },
        )
        source_ids = [result["source_id"] for result in results]
        hits = is_hit(source_ids, question["document_source_id"])
        other_evals.append(EvalItem(question["id"], hits))

    all_exam_guide_hits = [eval.hits for eval in exam_guide_evals]
    all_other_hits = [eval.hits for eval in other_evals]

    return {
        "exam_guide": {
            "num_questions": len(exam_guide_evals),
            "hit_rate": hit_rate(all_exam_guide_hits),
            "mrr": mrr(all_exam_guide_hits),
        },
        "other": {
            "num_questions": len(other_evals),
            "hit_rate": hit_rate(all_other_hits),
            "mrr": mrr(all_other_hits),
        },
    }


def main():
    from dotenv import load_dotenv

    load_dotenv()

    logger = getLogger(__name__)
    logger.info("Starting evaluation")

    memory_type, max_results = CONFIG.parse_search_eval_params()

    documents = []
    if memory_type == "runtime":
        documents = ingest()

    rag = get_rag(memory_type, logger, documents=documents)

    print(vector_search_eval(rag, max_results))
