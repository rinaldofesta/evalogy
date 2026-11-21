import json

from typer.testing import CliRunner

from tessera.cli import app


def cli(*args):
    return CliRunner().invoke(app, list(map(str, args)))


def success(*args):
    result = cli(*args, "--json")
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)
