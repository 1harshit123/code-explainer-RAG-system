import os
import chromadb
import json
from chromadb.utils import embedding_functions
from langchain_core.tools import tool
from langchain_groq import ChatGroq
from langchain.agents import create_agent
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser, PydanticOutputParser
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from typing import Generator
from pprint import pprint
from langchain_google_genai import ChatGoogleGenerativeAI
from pprint import pprint
import argparse   



BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VECTOR_PATH = os.getenv("CHROMA_PATH") or os.path.abspath(os.path.join(BASE_DIR, "../../vector_store"))
EMBEDDING_ENGINE = embedding_functions.DefaultEmbeddingFunction()
ENV_FILE_PATH = os.path.abspath(os.path.join(BASE_DIR, "../../.env"))
load_dotenv(dotenv_path=ENV_FILE_PATH)

GROQ_KEY = os.getenv("GROQ_API_KEY")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
    
os.environ["GROQ_API_KEY"] = GROQ_KEY
os.environ["GOOGLE_API_KEY"] = GOOGLE_API_KEY

class ChromaService:
    def __init__(self):
        self.client = chromadb.PersistentClient(path=VECTOR_PATH)

    def get_collection(self, collection_name):
        return self.client.get_collection(
            name=collection_name,
            embedding_function=EMBEDDING_ENGINE,
        )

    def delete_collection(self, name: str):
        self.client.delete_collection(name=name)

def getting_raw_search_results(query:str, collection_name: str):
    """This function will give the raw vector chunks closest to the query"""
    
    try:
        service = ChromaService()
        collection = service.get_collection(collection_name=collection_name)
        print("------ The name of collection-------")
        print(collection.name)
        print(f"Collection count: {collection.count()}")
    except Exception as e:
        print(f"Search Error: Could not find indexed collection on disk. Details: {e}")
        return None

    print(f"Querying database directly for: '{query}'")
    results = collection.query(
        query_texts=[query],
        n_results=5
    )
    print("------ The main last result return -------")
    print(results)
    return results

class QueryRouteModel(BaseModel):
    need_of_codebase_context: bool = Field(description="Does the user query require codebase context to answer? True or False")
    reasoning: str = Field(description="reasoning behind the decision of wheather this query needs the access of codebase or not")

class CodeAnalysisResult(BaseModel):
    # code_snippets: list[str] = Field(description="List of code snippets relevant to the user query")
    # metadatas: list[dict] = Field(description="List of metadata associated with the code snippets")
    # distances: list[float] = Field(description="List of distances associated with the code snippets")
    summary: str = Field(description="Summary of relevant modules")
    primary_function: str = Field(description="Main execution entry function")
    dependencies: list[str] = Field(description="Module dependencies/calls")


llm = ChatGoogleGenerativeAI(
    model="gemini-2.5-flash",
    temperature=0.5,
)

router = llm.with_structured_output(QueryRouteModel)

router_prompt = ChatPromptTemplate.from_messages([
    ("system", """Decide if answering the user's query requires retrieving code from the indexed repository.

Say True if the query asks about specific functions, files, logic, bugs, or implementation details in the codebase.
Say False if it's a greeting, general programming/conceptual question, or a question about how this assistant works."""),
    ("human", "{query}")
])

analysis_prompt = ChatPromptTemplate.from_messages([
    ("system", """Analyze the following code snippets, metadata, and distances retrieved from a codebase search for the user's query.
Code snippets: {code_snippets}
Metadata: {metadatas}
Distances: {distances}
Return a summary of relevant modules, the primary/entry function, and the module dependencies."""),
    ("human", "{input}")
])


router_chain = router_prompt | router

def stream_query_pipeline(user_query: str, collection_name: str):
    try:
        route = router_chain.invoke({"query": user_query})
    except Exception as e:

        route = QueryRouteModel(need_of_codebase_context=True, reasoning="routing failed, defaulting to retrieval")

    print(f"Route decision: needs_codebase_context={route.need_of_codebase_context} | {route.reasoning}")

    if not route.need_of_codebase_context:
        direct_prompt = ChatPromptTemplate.from_messages([
            ("system", "You are a helpful coding assistant. Answer directly and conversationally."),
            ("human", "{user_query}")
        ])
        direct_chain = direct_prompt | llm
        try:
            for chunk in direct_chain.stream({"user_query": user_query}):
                if chunk.content:
                    yield chunk.content
        except Exception as e:
            yield f"\n[Streaming Engine Crash Intercept]: {str(e)}"
        return

    raw_results = getting_raw_search_results(user_query, collection_name)

    if not raw_results or not raw_results.get('documents') or not raw_results['documents'][0]:
        yield "Error: No relevant code contextual markers found in the active database index cluster."
        return

    distances = raw_results["distances"][0]

    min_distance = min(distances)
    # max_index = distances.index(max_distance)

    if min_distance > 0.7:
        yield "I couldn't find code in this repo closely related to that question. Try rephrasing or being more specific."
        return

    try:
        structured_llm = llm.with_structured_output(CodeAnalysisResult)
        structured_analysis = structured_llm.invoke(
            analysis_prompt.format_messages(
                code_snippets=json.dumps(raw_results['documents'][0], indent=2, ensure_ascii=False),
                metadatas=json.dumps(raw_results['metadatas'][0], indent=2, ensure_ascii=False),
                distances=json.dumps(raw_results['distances'][0], indent=2),
                input=user_query,
            )
        )
    except Exception as e:
        yield f"Error: Failed to analyze codebase context. Details: {str(e)}"
        return

    stream_prompt = ChatPromptTemplate.from_messages([
        ("system", """You are an expert software engineer architecture analyzer agent.
Answer the user's specific query using the provided structural codebase analysis metadata report.
Format your final output using clean Markdown prose with explicit backticks for code symbols. Be brief, direct, and conversational.

Codebase Structural Report:
- Summary of relevant modules: {summary}
- Main execution entry function: {primary_function}
- Module dependencies/calls: {dependencies}
"""),
        ("human", "{user_query}")
    ])

    streaming_chain = stream_prompt | llm

    try:
        for chunk in streaming_chain.stream({
            "summary": structured_analysis.summary,
            "primary_function": structured_analysis.primary_function,
            "dependencies": ", ".join(structured_analysis.dependencies),
            "user_query": user_query
        }):
            if chunk.content:
                yield chunk.content
    except Exception as e:
        yield f"\n[Streaming Engine Crash Intercept]: {str(e)}"
                                    
    
    

# def analyze_codebase_query(user_query: str, raw_chroma_results: dict):
#     """
#     Extracts parallel list structures from raw database responses 
#     and pipes them into the LangChain + Groq parsing pipeline engine.
#     """
#     code_snippets_list = raw_chroma_results['documents'][0]
#     metadatas_list = raw_chroma_results['metadatas'][0]
#     distances_list = raw_chroma_results['distances'][0]

#     result = chain.invoke({
#         "input": user_query,
#         "code_snippets": json.dumps(code_snippets_list, indent=2, ensure_ascii=False),
#         "metadatas": json.dumps(metadatas_list, indent=2, ensure_ascii=False),
#         "distances": json.dumps(distances_list, indent=2),
#         "format_instructions": parser.get_format_instructions()
#     })

#     print("\n--- Structural LLM JSON Extraction Output ---")
#     print(json.dumps(result, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    query = "hi"

    # results = getting_raw_search_results(query, collection_name="repo_35f5cb27fc6fa522de907a9c55e62dbb")

    # pprint(results)

    result = router_chain.stream({"query":query})

    def understanding():
        for content in result:
            if content.content:
                yield content.content

        return

    understanding()


