LANGUAGE_NODE_CONFIG = {
    "python": {
        "function_definition": "function",
        "class_definition": "class",
    },

    "javascript": {
        "function_declaration": "function",
        "class_declaration": "class",
        "method_definition": "method",
        "arrow_function": "function",
    },

    "typescript": {
        "function_declaration": "function",
        "class_declaration": "class",
        "interface_declaration": "interface",
        "type_alias_declaration": "type_alias",
        "enum_declaration": "enum",
        "method_definition": "method",
        "arrow_function": "function",
    },

    "tsx": {
        "function_declaration": "function",
        "class_declaration": "class",
        "interface_declaration": "interface",
        "type_alias_declaration": "type_alias",
        "enum_declaration": "enum",
        "method_definition": "method",
        "arrow_function": "function",
    },

    "c": {
        "function_definition": "function",
        "struct_specifier": "struct",
        "enum_specifier": "enum",
        "union_specifier": "union",
    },

    "cpp": {
        "function_definition": "function",
        "class_specifier": "class",
        "struct_specifier": "struct",
        "enum_specifier": "enum",
        "union_specifier": "union",
        "namespace_definition": "namespace",
    },

    "java": {
        "class_declaration": "class",
        "interface_declaration": "interface",
        "enum_declaration": "enum",
        "record_declaration": "record",
        "method_declaration": "method",
        "constructor_declaration": "constructor",
    },

    "go": {
        "function_declaration": "function",
        "method_declaration": "method",
        "type_spec": "type",
    },

    "rust": {
        "function_item": "function",
        "struct_item": "struct",
        "enum_item": "enum",
        "trait_item": "trait",
        "impl_item": "implementation",
        "mod_item": "module",
    },

    "ruby": {
    "class": "class",
    "module": "module",
    "method": "function",
    "singleton_method": "function",
    },
    "php": {
        "class_declaration": "class",
        "interface_declaration": "interface",
        "trait_declaration": "trait",
        "enum_declaration": "enum",
        "method_declaration": "method",
        "function_definition": "function",
    },

    "csharp": {
        "class_declaration": "class",
        "interface_declaration": "interface",
        "struct_declaration": "struct",
        "enum_declaration": "enum",
        "record_declaration": "record",
        "method_declaration": "method",
        "constructor_declaration": "constructor",
    },
}


# Nodes whose children should inherit their name as a scope.
LANGUAGE_CONTAINER_NODES = {
    "python": {
        "class_definition",
    },

    "javascript": {
        "class_declaration",
    },

    "typescript": {
        "class_declaration",
        "interface_declaration",
    },

    "tsx": {
        "class_declaration",
        "interface_declaration",
    },

    "c": {
        "struct_specifier",
        "union_specifier",
    },

    "cpp": {
        "class_specifier",
        "struct_specifier",
        "namespace_definition",
        "union_specifier",
    },

    "java": {
        "class_declaration",
        "interface_declaration",
        "enum_declaration",
        "record_declaration",
    },

    "go": {
        "type_spec",
    },

    "rust": {
        "struct_item",
        "enum_item",
        "trait_item",
        "impl_item",
        "mod_item",
    },

    "ruby": {
        "class",
        "module",
    },

    "php": {
        "class_declaration",
        "interface_declaration",
        "trait_declaration",
        "enum_declaration",
    },

    "csharp": {
        "class_declaration",
        "interface_declaration",
        "struct_declaration",
        "enum_declaration",
        "record_declaration",
    },
}


LANGUAGE_CALL_NODES = {
    "python": {"call"},
    "javascript": {"call_expression", "new_expression"},
    "typescript": {"call_expression", "new_expression"},
    "tsx": {"call_expression", "new_expression"},
    "c": {"call_expression"},
    "cpp": {"call_expression"},
    "java": {"method_invocation", "object_creation_expression"},
    "go": {"call_expression"},
    "rust": {"call_expression", "macro_invocation"},
    "ruby": {"call", "method_call"},
    "php": {
        "function_call_expression",
        "member_call_expression",
        "scoped_call_expression",
    },
    "csharp": {
        "invocation_expression",
        "object_creation_expression",
    },
}