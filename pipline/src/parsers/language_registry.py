from functools import lru_cache
from pathlib import Path

from tree_sitter import Language, Parser

import tree_sitter_python
import tree_sitter_javascript
import tree_sitter_typescript
import tree_sitter_c
import tree_sitter_cpp
import tree_sitter_java
import tree_sitter_go
import tree_sitter_rust
import tree_sitter_ruby
import tree_sitter_php
import tree_sitter_c_sharp


# ---------------------------------------------------------
# 1. Language grammar registry
# ---------------------------------------------------------

LANGUAGE_FACTORIES = {
    "python": tree_sitter_python.language,
    "javascript": tree_sitter_javascript.language,
    "typescript": tree_sitter_typescript.language_typescript,
    "tsx": tree_sitter_typescript.language_tsx,
    "c": tree_sitter_c.language,
    "cpp": tree_sitter_cpp.language,
    "java": tree_sitter_java.language,
    "go": tree_sitter_go.language,
    "rust": tree_sitter_rust.language,
    "ruby": tree_sitter_ruby.language,
    "php": tree_sitter_php.language_php,
    "csharp": tree_sitter_c_sharp.language,
}


# ---------------------------------------------------------
# 2. File extension mapping
# ---------------------------------------------------------

EXTENSION_TO_LANGUAGE = {
    # Python
    ".py": "python",
    ".pyi": "python",

    # JavaScript
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",

    # TypeScript
    ".ts": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".tsx": "tsx",

    # C
    ".c": "c",
    ".h": "c",

    # C++
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".hh": "cpp",
    ".hxx": "cpp",

    # Java
    ".java": "java",

    # Go
    ".go": "go",

    # Rust
    ".rs": "rust",

    # Ruby
    ".rb": "ruby",

    # PHP
    ".php": "php",
    ".phtml": "php",

    # C#
    ".cs": "csharp",
}


# ---------------------------------------------------------
# 3. Get Tree-sitter Language
# ---------------------------------------------------------

@lru_cache(maxsize=None)
def get_language(language_name: str) -> Language:
    """
    Return a cached Tree-sitter Language object.
    """

    factory = LANGUAGE_FACTORIES.get(language_name)

    if factory is None:
        raise ValueError(
            f"Unsupported programming language: {language_name}"
        )

    return Language(factory())


# ---------------------------------------------------------
# 4. Get a fresh parser
# ---------------------------------------------------------

def get_parser(language_name: str) -> Parser:
    """
    Create a new Tree-sitter Parser.

    A fresh parser avoids sharing mutable parser state
    across concurrent repository indexing tasks.
    """

    language = get_language(language_name)

    return Parser(language)


# ---------------------------------------------------------
# 5. Detect language from file extension
# ---------------------------------------------------------

def get_language_from_extension(extension: str) -> str | None:
    """
    Resolve a file extension to a language name.
    """

    return EXTENSION_TO_LANGUAGE.get(extension.lower())


def get_language_from_file(filepath: str | Path) -> str | None:
    """
    Detect language from a file path.
    """

    extension = Path(filepath).suffix.lower()

    return get_language_from_extension(extension)


# ---------------------------------------------------------
# 6. Get parser directly from file path
# ---------------------------------------------------------

def get_parser_for_file(filepath: str | Path) -> Parser:
    """
    Return the appropriate parser for a source file.
    """

    language_name = get_language_from_file(filepath)

    if language_name is None:
        raise ValueError(
            f"Unsupported file extension: {Path(filepath).suffix}"
        )

    return get_parser(language_name)