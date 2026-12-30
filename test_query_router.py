from pipline.src.RAG.retrival import router_chain

queries = [
    "Find all JavaScript methods inside the AuthService class.",

    "Explain the User class in C++.",

    "Find Python functions related to authentication.",

    "Explain the authenticateUser function.",

    "Explain the authentication flow across the repository.",

    "Explain release.py.",

    "What is a programming language?",
]


for query in queries:

    print("\n" + "=" * 60)
    print("QUERY:", query)

    try:
        result = router_chain.invoke({
            "query": query
        })

        print("Category:", result.query_type)
        print("Language:", result.language)
        print("Symbol type:", result.symbol_type)
        print("Symbol name:", result.symbol_name)
        print("Filepath:", result.filepath)
        print("Parent class:", result.parent_class)

    except Exception as error:
        print("ERROR:", error)
