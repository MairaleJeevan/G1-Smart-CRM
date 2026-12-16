"""T-ARCH-02, T-ARCH-03 and the static part of T-ARCH-12 (LLD 1.17). No database.

Table names inside a foreign key of ``models.py`` are allowed: they are constraints, not
queries. Every other repository file is scanned.
"""

import ast
import importlib
import re
from pathlib import Path

from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import configure_mappers

import g1crm
from g1crm.shared.db.base import Base, TenantMixin

PRODUCTION_ROOT = Path(g1crm.__file__).resolve().parent
MODULES = PRODUCTION_ROOT / "modules"
MODELS = re.compile(r"^g1crm\.(?:modules\.(?P<module>\w+)\.repository|shared\.jobs)\.models$")

for _path in sorted(PRODUCTION_ROOT.rglob("models.py")):
    importlib.import_module(
        ".".join(_path.relative_to(PRODUCTION_ROOT.parent).with_suffix("").parts)
    )


def owner_of(model: type) -> str:
    """The module that owns a model, by the file that defines it."""
    match = MODELS.match(model.__module__)
    assert match is not None, f"{model.__module__}.{model.__name__} is not in a models module"
    return match["module"] or "shared.jobs"


def owners() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for mapper in Base.registry.mappers:
        for mapped in mapper.tables:
            found.setdefault(str(getattr(mapped, "name", "")), set()).add(owner_of(mapper.class_))
    return found


def foreign_references(source: str, module: str, tables: dict[str, set[str]]) -> list[str]:
    """Uses of another module's tables: its models imported, or its table named in SQL."""
    others = "|".join(sorted(name for name, owner in tables.items() if owner != {module}))
    sql = re.compile(rf"(?i)\b(?:from|join|update|into|using)\s+(?:\w+\.)?(?:{others})\b")
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        match node:
            case ast.ImportFrom(module=str(name)):
                names = [name, *(f"{name}.{alias.name}" for alias in node.names)]
            case ast.Import():
                names = [alias.name for alias in node.names]
            case ast.Subscript(
                value=ast.Attribute(attr="tables"), slice=ast.Constant(value=str(key))
            ):
                if tables.get(key.rpartition(".")[2], {module}) != {module}:
                    found.append(f"line {node.lineno}: metadata.tables[{key!r}]")
                continue
            case ast.Constant(value=str(value)) if sql.search(value):
                found.append(f"line {node.lineno}: SQL names another module's table")
                continue
            case _:
                continue
        for name in names:
            parts = name.split(".")
            if parts[:2] == ["g1crm", "modules"] and parts[3:4] == ["repository"]:
                if parts[2] != module:
                    found.append(f"line {node.lineno}: imports {name}")
    return found


def test_t_arch_02_every_table_belongs_to_exactly_one_module() -> None:
    tables = owners()
    assert set(tables) == {table.name for table in Base.metadata.tables.values()}
    assert {name: owner for name, owner in tables.items() if len(owner) != 1} == {}
    assert tables["leads"] == {"leads"}
    assert tables["jobs"] == {"shared.jobs"}


def test_t_arch_02_no_repository_uses_another_modules_table() -> None:
    tables = owners()
    problems: list[str] = []
    scanned = 0
    for path in sorted(MODULES.glob("*/repository/**/*.py")):
        if path.name == "models.py":
            continue
        scanned += 1
        module = path.relative_to(MODULES).parts[0]
        for problem in foreign_references(path.read_text(encoding="utf-8"), module, tables):
            problems.append(f"{path.relative_to(PRODUCTION_ROOT)}: {problem}")
    assert scanned > 10
    assert problems == []


def test_the_scan_finds_what_it_looks_for() -> None:
    tables = owners()
    for source in (
        "from g1crm.modules.leads.repository.models import Lead",
        "import g1crm.modules.leads.repository.models",
        "text('SELECT 1 FROM public.leads')",
        "text('SELECT 1 FROM tasks JOIN leads ON true')",
        "Base.metadata.tables['leads']",
    ):
        assert foreign_references(source, "work", tables), source
        assert "leads" not in source or not foreign_references(
            source.replace("tasks JOIN ", ""), "leads", tables
        ), source


def test_t_arch_03_no_relationship_crosses_modules() -> None:
    configure_mappers()
    crossing = [
        str(relationship)
        for mapper in Base.registry.mappers
        for relationship in mapper.relationships
        if owner_of(relationship.mapper.class_) != owner_of(mapper.class_)
    ]
    assert crossing == []


def test_t_arch_12_every_tenant_model_has_the_composite_key() -> None:
    """The database half (forced RLS) is in ``tests/db/test_schema.py``."""
    tenant_models = [m for m in Base.registry.mappers if issubclass(m.class_, TenantMixin)]
    assert len(tenant_models) >= 19
    for mapper in tenant_models:
        mapped = Base.metadata.tables[str(mapper.local_table)]
        keys = [mapped.primary_key] + [
            c for c in mapped.constraints if isinstance(c, UniqueConstraint)
        ]
        assert "organization_id" in mapped.columns, mapped.name
        assert not mapped.columns["organization_id"].nullable, mapped.name
        assert ["organization_id", "id"] in [[c.name for c in k.columns] for k in keys], mapped.name


def test_every_table_with_an_organization_column_is_a_tenant_model_or_a_listed_exception() -> None:
    """A new table cannot leave out ``TenantMixin`` unnoticed (LLD 2.1.4, 2.6.1)."""
    tenant = {
        str(m.local_table) for m in Base.registry.mappers if issubclass(m.class_, TenantMixin)
    }
    with_column = {
        name for name, t in Base.metadata.tables.items() if "organization_id" in t.columns
    }
    assert with_column - tenant == {
        "ai_usage",
        "jobs",
        "platform.organization_closures",
        # LLD 2.3.2: reached only through the crm_fn_auth functions, never by crm_tenant.
        "auth.credentials",
        "auth.sessions",
    }
