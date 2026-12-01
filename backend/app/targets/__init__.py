"""Target-language adapters. Add a target by implementing TargetAdapter and registering it here."""
from __future__ import annotations

import re
from abc import ABC, abstractmethod

from .. import sandbox
from ..cobol.parser import Program


class TargetAdapter(ABC):
    """Code generation, mapping, compilation, isolated execution, output normalisation, capabilities."""

    id: str
    name: str
    worker_kind: str  # sandbox kind used to compile/execute this target
    file_language: str  # autopsy language id for uploaded candidate files
    translator_version: str
    numeric_model: str
    status = "implemented"

    @abstractmethod
    def generate(self, prog: Program, source: str) -> dict:
        """Return {code, mapping[{cobol, target, kind}], filename, translator_version, entry}."""

    def entry_for(self, code: str) -> str | None:
        """Entry point (e.g. Java main class) for generated or uploaded code."""
        return None

    def available(self) -> bool:
        return sandbox.kind_available(self.worker_kind)

    def execute(self, code: str, cases: list[dict], trusted: bool = False, jvm_mode: str = "per-case") -> dict:
        """jvm_mode="shared" (one warm JVM, fresh class loader per case) only for trusted generated or approved
        candidates; arbitrary uploaded Java always gets a new JVM process per case."""
        res = sandbox.run_batch(self.worker_kind, code, cases, trusted=trusted, main_class=self.entry_for(code),
                                jvm_mode=jvm_mode)
        for c in res["cases"]:
            c["stdout"] = self.normalize_output(c["stdout"])
        return res

    def compile(self, code: str) -> dict:
        """Compile only (zero cases). Interpreted targets report compile=None."""
        return self.execute(code, [])

    @staticmethod
    def normalize_output(stdout: str) -> str:
        return stdout.replace("\r\n", "\n")

    def unsupported_constructs(self) -> list[str]:
        return []

    def capabilities(self) -> dict:
        return {"id": self.id, "name": self.name, "status": self.status, "available": self.available(),
                "worker_kind": self.worker_kind, "translator_version": self.translator_version,
                "numeric_model": self.numeric_model, "generate": True, "compile": self.worker_kind == "java",
                "execute_isolated": self.available(), "source_mapping": True,
                "target_specific_unsupported": self.unsupported_constructs(),
                "packaging": "standalone source file"}


class PythonAdapter(TargetAdapter):
    id, name, worker_kind, file_language = "python", "Python 3", "python", "python"
    numeric_model = "decimal.Decimal (exact +,-,*; GnuCOBOL-truncated division)"

    @property
    def translator_version(self):
        from ..cobol.translator import TRANSLATOR_VERSION
        return TRANSLATOR_VERSION

    def generate(self, prog, source):
        from ..cobol.translator import translate
        res = translate(prog, source)  # Phase 1 translator, unchanged interface
        for m in res["mapping"]:
            m["target"] = m["python"]
        return {**res, "filename": prog.program_id.lower().replace("-", "_") + ".py", "entry": None}


class JavaAdapter(TargetAdapter):
    id, name, worker_kind, file_language = "java", "Java 17 (standalone)", "java", "java"
    numeric_model = "java.math.BigDecimal (exact +,-,*; GnuCOBOL-truncated division)"

    @property
    def translator_version(self):
        from .java_translator import JAVA_TRANSLATOR_VERSION
        return JAVA_TRANSLATOR_VERSION

    def generate(self, prog, source):
        from .java_translator import translate_java
        res = translate_java(prog, source)
        for m in res["mapping"]:
            m["target"] = m["java"]
        return {**res, "entry": res["class_name"]}

    def entry_for(self, code):
        if re.search(r"^\s*package\s", code, re.M):
            raise ValueError("Java candidates must be in the default package")
        m = re.search(r"\bpublic\s+(?:final\s+)?class\s+([A-Za-z_][A-Za-z0-9_]*)", code)
        if not m:
            raise ValueError("Java candidate needs a public class")
        return m.group(1)

    def unsupported_constructs(self):
        return ["** with a non-literal or non-integer exponent"]


PLANNED = [
    {"id": "csharp", "name": "C# / .NET", "status": "planned"},
    {"id": "typescript", "name": "TypeScript / Node.js", "status": "planned"},
    {"id": "go", "name": "Go", "status": "planned"},
    {"id": "rust", "name": "Rust", "status": "planned"},
]

REGISTRY: dict[str, TargetAdapter] = {a.id: a for a in (PythonAdapter(), JavaAdapter())}


def get(target_id: str) -> TargetAdapter:
    if target_id in REGISTRY:
        return REGISTRY[target_id]
    if any(p["id"] == target_id for p in PLANNED):
        raise ValueError(f"target {target_id} is planned, not implemented")
    raise ValueError(f"unknown target {target_id}")


def by_file_language(lang: str) -> TargetAdapter | None:
    return next((a for a in REGISTRY.values() if a.file_language == lang), None)


def catalogue() -> list[dict]:
    return [a.capabilities() for a in REGISTRY.values()] + [
        {**p, "available": False, "generate": False, "execute_isolated": False} for p in PLANNED]
