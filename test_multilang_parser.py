from pipline.src.parsers.generic_parser import (
    extract_language_chunks,
)


SAMPLES = {
    "python": (
        "test.py",
        """
class Greeter:
    def greet(self, name):
        return name

def main():
    pass
"""
    ),

    "javascript": (
        "test.js",
        """
class Greeter {
    greet(name) {
        return name;
    }
}

function main() {}
const add = (a, b) => a + b;
"""
    ),

    "typescript": (
        "test.ts",
        """
interface User {
    name: string;
}

class Greeter {
    greet(name: string): string {
        return name;
    }
}

function main(): void {}
"""
    ),

    "tsx": (
        "test.tsx",
        """
type Props = { name: string };

export const App = ({ name }: Props) => {
    return <div>{name}</div>;
};
"""
    ),

    "c": (
        "test.c",
        """
struct User {
    int id;
};

int add(int a, int b) {
    return a + b;
}
"""
    ),

    "cpp": (
        "test.cpp",
        """
class Greeter {
public:
    void greet() {}
};

namespace app {
    int add(int a, int b) {
        return a + b;
    }
}
"""
    ),

    "java": (
        "Greeter.java",
        """
interface Greeting {}

class Greeter implements Greeting {
    Greeter() {}

    void greet() {}
}
"""
    ),

    "go": (
        "main.go",
        """
package main

type User struct {
    Name string
}

func add(a int, b int) int {
    return a + b
}

func (u User) greet() {}
"""
    ),

    "rust": (
        "main.rs",
        """
struct User {
    name: String,
}

trait Greeting {}

impl User {
    fn greet(&self) {}
}

fn main() {}
"""
    ),

    "ruby": (
        "main.rb",
        """
class Greeter
    def greet(name)
        name
    end
end

def main
end
"""
    ),

    "php": (
        "index.php",
        """
<?php

interface Greeting {}

class Greeter implements Greeting {
    public function greet($name) {
        return $name;
    }
}

function main() {}
"""
    ),

    "csharp": (
        "Greeter.cs",
        """
interface IGreeting {}

class Greeter : IGreeting {
    public Greeter() {}

    public void Greet() {}
}
"""
    ),
}


for language, (filepath, source) in SAMPLES.items():

    print(f"\n{'=' * 50}")
    print(f"LANGUAGE: {language.upper()}")
    print("=" * 50)

    chunks = extract_language_chunks(
        source_code=source,
        filepath=filepath,
        language=language,
    )

    for chunk in chunks:
        print(
            f"{chunk['type']:15} "
            f"{chunk['name']:20} "
            f"Parent: {chunk['parent_class']}"
        )

    print("Total chunks:", len(chunks))
