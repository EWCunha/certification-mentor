from openai import OpenAI
from typing import Any, Optional, Union
from logging import getLogger
from openai.types.responses import Response
from agent.index_interface import SearchIndex
from config.config import CONFIG


def api_input_item(item: Any) -> Any:
    """Drop output-only fields before a stored turn is sent back to the model."""

    if hasattr(item, "model_dump"):
        data = item.model_dump(mode="json", by_alias=True, exclude_none=True)
    elif isinstance(item, dict):
        data = {key: value for key, value in item.items() if value is not None}
        if "async_" in data and "async" not in data:
            data["async"] = data.pop("async_")
        else:
            data.pop("async_", None)
    else:
        return item
    return data


class RAGBase:
    index: SearchIndex
    llm_client: OpenAI
    model: str

    def __init__(
        self,
        index: SearchIndex,
        llm_client: OpenAI,
        model: Optional[str] = None,
    ):
        self.index = index
        self.llm_client = llm_client
        self.model = model or CONFIG.get("model").get("generation")

    def search(
        self,
        query: str,
        num_results: int = 5,
        boost_dict: Optional[dict[str, float]] = None,
        filter_dict: Optional[dict[str, Any]] = {"enabled": True},
    ) -> Union[list, list[dict]]:
        logger = getLogger(__name__)
        logger.debug(
            f"Searching index for: {query}, boost dict: {boost_dict}, filter dict: {filter_dict}, number of results: {num_results}"
        )

        return self.index.search(
            query,
            num_results=num_results,
            boost_dict=boost_dict,
            filter_dict=filter_dict,
        )

    def llm(self, messages: list[dict[str, Any]], tools: list = []) -> Response:
        logger = getLogger(__name__)
        model_input = [api_input_item(item) for item in messages]
        logger.debug(f"LLM call: {model_input[-1]}")

        try:
            response = self.llm_client.responses.create(
                model=self.model, input=model_input, tools=tools, max_tool_calls=6
            )
        except Exception:
            logger.exception("OpenAI responses call failed")
            raise

        logger.debug(f"LLM response: {response}")

        return response

    def build_context(
        self,
        search_results: list[dict],
        fields: list[str] = ["title", "cca_f_domain", "notes", "text"],
    ) -> str:
        logger = getLogger(__name__)
        logger.debug(f"Building context for search results: {search_results}")

        lines = []

        for doc in search_results:
            for field in fields:
                lines.append(f"{field}: {doc[field]}")

            lines.append("")

        return "\n".join(lines).strip()
