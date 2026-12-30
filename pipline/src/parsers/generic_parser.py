from pathlib import Path

from pipline.src.parsers.language_registry import (
    get_parser,
    get_language_from_file,
)

from pipline.src.parsers.node_configs import (
    LANGUAGE_NODE_CONFIG,
    LANGUAGE_CONTAINER_NODES,
    LANGUAGE_CALL_NODES,
)


IDENTIFIER_TYPES = {
    "identifier",
    "type_identifier",
    "field_identifier",
    "property_identifier",
    "namespace_identifier",
    "constant",
    "name",
}


CLASS_LIKE_TYPES = {
    "class",
    "interface",
    "struct",
    "union",
    "enum",
    "trait",
    "record",
    "implementation",
}


def _text(node, src_bytes):
    if node is None:
        return ""

    return src_bytes[node.start_byte:node.end_byte].decode(
        "utf-8",
        errors="ignore"
    )


def _find_declarator_name(node, src_bytes):
    """
    Resolve function names inside C/C++ declarators.
    """

    if node is None:
        return ""

    if node.type in IDENTIFIER_TYPES:
        return _text(node, src_bytes)

    # Follow nested pointer/function declarators first.
    declarator = node.child_by_field_name("declarator")

    if declarator is not None:
        return _find_declarator_name(declarator, src_bytes)

    # Qualified names such as Namespace::function.
    if node.type in {"qualified_identifier", "scoped_identifier"}:
        return _text(node, src_bytes)

    for child in node.named_children:
        if child.type in IDENTIFIER_TYPES:
            return _text(child, src_bytes)

    return ""


def _get_name(node, ancestors, src_bytes):
    """
    Extract a symbol name using language-specific AST fields.
    """

    name_node = node.child_by_field_name("name")

    if name_node is not None:
        return _text(name_node, src_bytes)

    # C and C++ function definitions.
    declarator = node.child_by_field_name("declarator")

    if declarator is not None:
        name = _find_declarator_name(declarator, src_bytes)

        if name:
            return name

    # JavaScript/TypeScript arrow functions assigned to variables.
    if node.type == "arrow_function":
        for ancestor in reversed(ancestors):
            if ancestor.type == "variable_declarator":
                return _text(
                    ancestor.child_by_field_name("name"),
                    src_bytes
                )

    # Rust implementation blocks: impl User.
    type_node = node.child_by_field_name("type")

    if node.type == "impl_item" and type_node:
        return _text(type_node, src_bytes)

    return ""


def _get_type(
    language,
    node,
    default_type,
    parent_class=None,
):
    """
    Resolve the semantic type of an extracted declaration.
    """

    # Go type declarations
    if language == "go" and node.type == "type_spec":
        type_node = node.child_by_field_name("type")

        if type_node:
            if type_node.type == "struct_type":
                return "struct"

            if type_node.type == "interface_type":
                return "interface"

            return "type_alias"

    # Language-specific declarations that become methods
    # when enclosed in a class or implementation block.
    method_nodes = {
        "python": {"function_definition"},
        "cpp": {"function_definition"},
        "rust": {"function_item"},
        "ruby": {"method", "singleton_method"},
    }

    if (
        parent_class
        and node.type in method_nodes.get(language, set())
    ):
        return "method"

    return default_type


def _get_parent_class(scopes):
    """
    Find the nearest enclosing class-like scope.
    """

    for scope in reversed(scopes):
        if scope["type"] in CLASS_LIKE_TYPES:
            return scope["name"]

    return None


def _get_signature(node, src_bytes):
    """
    Extract the declaration prefix before its body.
    """

    body = node.child_by_field_name("body")

    if body is not None:
        signature = src_bytes[
            node.start_byte:body.start_byte
        ].decode("utf-8", errors="ignore")

        return signature.strip().rstrip("{").strip()

    raw = _text(node, src_bytes)

    return raw.splitlines()[0].strip() if raw else ""


def _get_docstring(node, src_bytes, language):
    """
    Extract Python docstrings.
    Other languages can receive dedicated documentation
    extraction later.
    """

    if language != "python":
        return ""

    body = node.child_by_field_name("body")

    if body is None or not body.named_children:
        return ""

    first_statement = body.named_children[0]

    if first_statement.type != "expression_statement":
        return ""

    for child in first_statement.named_children:
        if child.type == "string":
            raw = _text(child, src_bytes)

            return raw.strip("\"'").strip()

    return ""


def _get_decorators(node, src_bytes):
    decorators = []

    for child in node.children:
        if child.type in {
            "decorator",
            "attribute_list",
            "marker_annotation",
            "annotation",
        }:
            decorators.append(_text(child, src_bytes).strip())

    return decorators


def _get_calls(node, src_bytes, language):
    calls = set()

    call_nodes = LANGUAGE_CALL_NODES.get(language, set())

    def walk(current):
        if current.type in call_nodes:
            target = None

            for field in ("function", "name", "method"):
                target = current.child_by_field_name(field)

                if target is not None:
                    break

            if target is None and current.named_children:
                target = current.named_children[0]

            if target is not None:
                name = _text(target, src_bytes)

                if name and len(name) < 100:
                    calls.add(name)

        for child in current.named_children:
            walk(child)

    walk(node)

    return sorted(calls)


def _get_go_receiver(node, src_bytes):
    receiver = node.child_by_field_name("receiver")

    if receiver is None:
        return None

    for child in receiver.named_children:
        type_node = child.child_by_field_name("type")

        if type_node is not None:
            return _text(type_node, src_bytes).strip("*")

    return None


def _build_embed_text(
    name,
    signature,
    docstring,
    calls,
    decorators,
    filepath,
    parent_class,
    source,
    language,
):
    parts = [
        f"File: {filepath}",
        f"Language: {language}",
    ]

    if parent_class:
        parts.append(f"Parent: {parent_class}")

    parts.extend([
        f"Name: {name}",
        f"Type signature: {signature}",
    ])

    if decorators:
        parts.append(f"Decorators: {', '.join(decorators)}")

    if docstring:
        parts.append(f"Description: {docstring}")

    if calls:
        parts.append(f"Calls: {', '.join(calls[:15])}")

    parts.append(f"\nSource code:\n{source}")

    return "\n".join(parts)


def _build_chunk(
    node,
    ancestors,
    scopes,
    src_bytes,
    filepath,
    language,
    symbol_type,
):
    name = _get_name(node, ancestors, src_bytes)

    # Ignore anonymous declarations for now.
    if not name:
        return None

    parent_class = _get_parent_class(scopes)

    # Go methods declare their associated type through a receiver.
    if language == "go" and node.type == "method_declaration":
        parent_class = _get_go_receiver(node, src_bytes) or parent_class

    symbol_type = _get_type(
    language,
    node,
    symbol_type,
    parent_class=parent_class,
)

    raw_source = _text(node, src_bytes)

    signature = _get_signature(node, src_bytes)
    docstring = _get_docstring(node, src_bytes, language)
    decorators = _get_decorators(node, src_bytes)
    calls = _get_calls(node, src_bytes, language)

    parent_scope = "::".join(
        scope["name"] for scope in scopes
    ) or None

    start_line = node.start_point.row + 1
    end_line = node.end_point.row + 1

    chunk_id = (
        f"{filepath}::"
        f"{parent_scope + '::' if parent_scope else ''}"
        f"{name}::{node.start_byte}"
    )

    embed_text = _build_embed_text(
        name=name,
        signature=signature,
        docstring=docstring,
        calls=calls,
        decorators=decorators,
        filepath=filepath,
        parent_class=parent_class,
        source=raw_source,
        language=language,
    )

    return {
        "id": chunk_id,
        "name": name,
        "type": symbol_type,
        "language": language,
        "parent_class": parent_class,
        "parent_scope": parent_scope,
        "filepath": filepath,
        "start_line": start_line,
        "end_line": end_line,
        "signature": signature,
        "docstring": docstring,
        "decorators": decorators,
        "calls": calls,
        "source": raw_source,
        "embed_text": embed_text,
    }


def extract_language_chunks(
    source_code: str,
    filepath: str,
    language: str | None = None,
) -> list[dict]:
    """
    Extract code declarations using the appropriate
    Tree-sitter grammar.

    Returns a standard list of code chunks.
    """

    if language is None:
        language = get_language_from_file(filepath)

    if language is None:
        raise ValueError(
            f"Cannot determine language for: {filepath}"
        )

    if language not in LANGUAGE_NODE_CONFIG:
        raise ValueError(
            f"Unsupported language: {language}"
        )

    src_bytes = source_code.encode("utf-8")

    parser = get_parser(language)
    tree = parser.parse(src_bytes)

    chunks = []

    declaration_config = LANGUAGE_NODE_CONFIG[language]
    container_config = LANGUAGE_CONTAINER_NODES[language]

    def walk(node, ancestors=(), scopes=()):
        symbol_type = declaration_config.get(node.type)

        if symbol_type:
            chunk = _build_chunk(
                node=node,
                ancestors=ancestors,
                scopes=scopes,
                src_bytes=src_bytes,
                filepath=filepath,
                language=language,
                symbol_type=symbol_type,
            )

            if chunk:
                chunks.append(chunk)

        next_scopes = scopes

        # Update scope for nested declarations.
        if node.type in container_config:
            name = _get_name(node, ancestors, src_bytes)

            if name:
                current_type = _get_type(
                    language,
                    node,
                    declaration_config.get(node.type, "scope"),
                )

                next_scopes = scopes + ({
                    "name": name,
                    "type": current_type,
                },)

        for child in node.named_children:
            walk(
                child,
                ancestors + (node,),
                next_scopes,
            )

    walk(tree.root_node)

    return chunks