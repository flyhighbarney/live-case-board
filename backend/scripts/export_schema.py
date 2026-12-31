"""Write the GraphQL schema to the frontend, where TypeScript types are generated from it.

Run from backend/:  python -m scripts.export_schema
"""

from pathlib import Path

from app.schema import schema

target = Path(__file__).resolve().parents[2] / "frontend" / "schema.graphql"
target.write_text(schema.as_str() + "\n", encoding="utf-8", newline="\n")
print(f"wrote {target}")
