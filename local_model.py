"""Optional CPU inference. No remote model service. One model cached per process."""

import json
import os
import re
from functools import lru_cache

from langchain_core.language_models.llms import LLM
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel


@lru_cache(maxsize=1)
def load(path):
    from llama_cpp import Llama

    return Llama(model_path=path, n_ctx=2048, n_threads=5, verbose=False)


class LocalJSON(LLM):
    schema_spec: dict

    @property
    def _llm_type(self):
        return "llama-cpp-json"

    def _call(self, prompt, stop=None, run_manager=None, **kwargs):
        llm = load(os.environ["VISIT_GGUF"])
        response = llm.create_chat_completion(
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object", "schema": self.schema_spec},
            temperature=0,
            max_tokens=220,
            stop=stop,
        )
        return response["choices"][0]["message"]["content"]


class Phrases(BaseModel):
    problem: str
    landmark: str


def enrich(text, parsed):
    from language import slot_candidates

    if parsed.unavailable or parsed.opt_out or parsed.unclear:
        return parsed
    chunks = [
        x.strip()
        for x in re.split(r"[,;।\n]", text)
        if x.strip() and not slot_candidates(x)
    ]
    if not 2 <= len(chunks) <= 6:
        return parsed
    spec = Phrases.model_json_schema()
    for item in spec["properties"].values():
        item["enum"] = chunks
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "Return JSON with problem (appliance fault) and landmark (location) copied from different phrases. 'के पास' means near.",
            ),
            ("human", "Phrases: {phrases}"),
        ]
    )
    chain = (
        prompt
        | LocalJSON(schema_spec=spec)
        | PydanticOutputParser(pydantic_object=Phrases)
    )
    value = chain.invoke({"phrases": json.dumps(chunks, ensure_ascii=False)})
    # Use exact lexical evidence if the tiny model swaps fields or repeats a phrase.
    valid = (
        value.problem in chunks
        and value.landmark in chunks
        and value.problem != value.landmark
        and value.landmark == parsed.landmark
    )
    if valid and (not parsed.problem or parsed.problem == value.problem):
        parsed.problem = value.problem
    return parsed
