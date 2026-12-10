import shutil
import subprocess
from pathlib import Path


def test_type_check_follows_ontology_imports(tmp_path):
    config = Path(__file__).resolve().parents[1] / "pyproject.toml"
    shutil.copyfile(config, tmp_path / config.name)
    package = tmp_path / "src" / "evalogy"
    ontology = package / "ontology"
    ontology.mkdir(parents=True)
    (package / "__init__.py").touch()
    (ontology / "__init__.py").touch()
    for name in ("imported.py", "unrelated.py"):
        (package / name).write_text("len(1)\n")
    (ontology / "model.py").write_text(
        "from evalogy import imported\n"
        "from pydantic import BaseModel\n\n"
        "class Record(BaseModel):\n"
        "    count: int\n\n"
        "Record(count='one')\n"
        "len(1)\n\n"
        "def untyped():\n"
        "    pass\n"
    )

    result = subprocess.run(["mypy"], cwd=tmp_path, capture_output=True, text=True, timeout=60)

    assert result.returncode == 1, result.stdout + result.stderr
    for diagnostic in (
        "ontology/model.py:7: error:",
        "ontology/model.py:8: error:",
        "ontology/model.py:10: error:",
        "evalogy/imported.py:1: error:",
    ):
        assert diagnostic in result.stdout, result.stdout
    assert "unrelated.py" not in result.stdout
