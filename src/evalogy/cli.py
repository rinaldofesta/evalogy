"""The single Evalogy command-line interface."""

from __future__ import annotations

import json
import os
import sys
import threading
import webbrowser
from contextlib import ExitStack, nullcontext, redirect_stderr, redirect_stdout
from contextvars import ContextVar
from enum import Enum
from functools import wraps
from pathlib import Path

import click
import typer
from dotenv import load_dotenv
from typer.core import TyperGroup

from evalogy import __version__, paths, providers
from evalogy import catalog as catalog_module
from evalogy.api.providers import FIELD_API_KEY, PROVIDERS, is_connectable
from evalogy.api.scrub import scrub_error
from evalogy.errors import (
    EvalogyError,
    ExitCode,
    GateFailed,
    NotConnectedError,
    SpecError,
)
from evalogy.models import SAFE_NAME, parse_calendar_date
from evalogy.report.compare import compare_reports
from evalogy.report.leaderboard import (
    _is_safe_repo_relative_path,
    _repo_relative,
    _sha256_file,
    extract_rows,
    render_leaderboard,
    render_manifest,
    row_metric_mismatches,
)
from evalogy.report.models import ReportError
from evalogy.report.render import render_markdown
from evalogy.report.serialize import report_to_dict
from evalogy.runner import execute, plan, run_result_payload
from evalogy.sealing import (
    build_is_sealed,
    organisation_is_sealed,
    private_execution,
    private_write,
    raw_is_sealed,
    sealed_identity,
    sealed_log,
    sealed_ontology,
    sealed_summary,
    suite_is_sealed,
)
from evalogy.store import RunRecord, RunStore
from evalogy.verdict import verdict_of

try:
    from typer._click.exceptions import UsageError
except ImportError:
    from click.exceptions import UsageError


def _private_arguments(name: str, params: dict) -> bool:
    if params.get("sealed") or params.get("protocol") or name in ("commit", "verify-commitment", "unseal"):
        return True
    for source in (params.get("clean_instances"), params.get("conflict_plan")):
        if source and organisation_is_sealed(Path(source).resolve().parent.parent):
            return True
    if raw := params.get("raw"):
        return raw_is_sealed(Path(raw)) or organisation_is_sealed(Path(raw).resolve().parent)
    if organisation := params.get("organisation"):
        if organisation_is_sealed(Path(organisation)):
            return True
    if any(sealed_ontology(params.get(key)) for key in ("built", "path", "ontology", "reference")):
        return True
    if build := params.get("build"):
        if build_is_sealed(Path(build)):
            return True
    suite = params.get("suite") or (params.get("ref") if name == "validate" else None)
    if suite:
        return suite_is_sealed(Path(suite)) if str(suite).endswith(".json") else catalog_module.sealed_suite(suite, paths.suites_dir())
    store = RunStore(paths.home())
    logs = params.get("logs") or []
    if manifest := params.get("manifest"):
        try:
            logs = _manifest_logs(json.loads(Path(manifest).read_bytes()), Path(manifest))
        except (OSError, ValueError, AttributeError):
            pass
    for ref in (params.get("ref"), params.get("a"), params.get("b"), params.get("log"), *logs):
        if ref is None:
            continue
        if str(ref).endswith(".eval") and Path(ref).is_file():
            from evalogy.report.log_adapter import sealed_log_counts

            if sealed_log_counts(Path(ref)) is not None:
                return True
            continue
        try:
            if ref == "latest":
                latest = next((r for r in store.list(include_archived=True) if r.data["source"] != "bundled"), None)
                if latest and latest.sealed:
                    return True
            elif store.get(str(ref)).sealed:
                return True
        except SpecError:
            continue
    return False


class _NoArgsHelpGroup(TyperGroup):
    """Click treats implicit help as a usage error; Evalogy treats it as success."""

    def parse_args(self, ctx: click.Context, args: list[str]) -> list[str]:
        if not args and self.no_args_is_help and not ctx.resilient_parsing:
            click.echo(ctx.get_help())
            ctx.exit()
        ctx.obj = tuple(args)
        return super().parse_args(ctx, args)

    def invoke(self, ctx):
        try:
            return super().invoke(ctx)
        except UsageError:
            name = ctx.invoked_subcommand
            command = self.get_command(ctx, name) if name else None
            if command is None or isinstance(command, TyperGroup):
                raise
            argv = list(ctx.obj[ctx.obj.index(name) + 1:])
            with command.make_context(name, argv.copy(), resilient_parsing=True, ignore_unknown_options=True) as parsed:
                if "--sealed" not in argv and not _private_arguments(name, parsed.params):
                    raise
            error = SpecError("Invalid arguments for a sealed protocol or organisation.")
            if "--json" in argv:
                _print_json(_error_payload(error))
            else:
                typer.echo(str(error), err=True)
            raise typer.Exit(code=int(error.exit_code)) from None


app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    rich_markup_mode=None,
    cls=_NoArgsHelpGroup,
)
leaderboard_app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    rich_markup_mode=None,
    cls=_NoArgsHelpGroup,
)
app.add_typer(leaderboard_app, name="leaderboard")
ontology_app = typer.Typer(no_args_is_help=True, cls=_NoArgsHelpGroup)
app.add_typer(ontology_app, name="ontology")


class EngineOption(str, Enum):
    deterministic = "deterministic"
    llm = "llm"


class CatalogSection(str, Enum):
    suites = "suites"
    models = "models"
    scorers = "scorers"
    providers = "providers"


class Context:
    """Paths and storage resolved together from the current Evalogy environment."""

    def __init__(self) -> None:
        self.home = paths.home()
        self.store = RunStore(self.home)
        self.suites_dir = paths.suites_dir()
        self.env_file = paths.env_file()
        load_dotenv(self.env_file, interpolate=False, override=False)


def _print_json(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False))


_private_output: ContextVar[ExitStack | None] = ContextVar("private_output", default=None)


def _protect(sealed: bool) -> bool:
    if sealed and _private_output.get() is None:
        stack = ExitStack()
        _private_output.set(stack)
        sink = stack.enter_context(open(os.devnull, "w"))
        stack.enter_context(redirect_stdout(sink))
        stack.enter_context(redirect_stderr(sink))
    return sealed


def _publish() -> None:
    if stack := _private_output.get():
        stack.close()


def _sealed_output(payload: dict, json_output: bool, out: Path | None = None, *, protocol: Path | None = None) -> None:
    from evalogy.ontology.protocol import Protocol

    nonce = Protocol.load(protocol).nonce if protocol is not None else None
    summary = sealed_summary({"sealed": True, **payload}, nonce)
    if out is not None:
        private_write(out, (json.dumps(summary, indent=2) + "\n").encode())
    _publish()
    if json_output:
        _print_json(summary)
    else:
        typer.echo("Organisation is sealed.")
        typer.echo(json.dumps({k: v for k, v in summary.items() if k != "sealed"}, indent=2))


def _print_digest(digest: str, json_output: bool, *, verified: bool = False) -> None:
    _publish()
    if json_output:
        _print_json({**({"ok": True} if verified else {}), "digest": digest})
    else:
        typer.echo(digest)


def _error_payload(exc: EvalogyError) -> dict:
    return {
        "ok": False,
        "error": {
            "code": ExitCode(exc.exit_code).name.lower(),
            "message": str(exc),
            "fix": getattr(exc, "fix", None),
        },
    }


def _guard(command):
    """Give every command the same redacted errors, JSON envelope, and exit codes."""

    @wraps(command)
    def guarded(*args, **kwargs):
        token = _private_output.set(None)
        json_output = bool(kwargs.get("json_output", False))
        try:
            return command(*args, **kwargs)
        except KeyboardInterrupt:
            raise typer.Exit(code=130) from None
        except typer.Exit:
            raise
        except EvalogyError as exc:
            _publish()
            if _private_output.get():
                exc = type(exc)("Sealed protocol or organisation: operation failed.")
            if json_output:
                _print_json(_error_payload(exc))
            else:
                typer.echo(f"error: {exc}", err=True)
                if fix := getattr(exc, "fix", None):
                    typer.echo(f"fix: {fix}", err=True)
            raise typer.Exit(code=int(exc.exit_code)) from None
        except Exception as exc:  # noqa: BLE001 — this is the no-traceback CLI boundary
            _publish()
            error = EvalogyError("Sealed protocol or organisation: operation failed." if _private_output.get()
                                 else scrub_error(f"{type(exc).__name__}: {exc}"))
            if json_output:
                _print_json(_error_payload(error))
            else:
                typer.echo(f"error: {error}", err=True)
            raise typer.Exit(code=int(error.exit_code)) from None

        finally:
            _publish()
            _private_output.reset(token)

    return guarded


def _record_for_ref(context: Context, ref: str) -> RunRecord:
    if ref != "latest":
        record = context.store.get(ref)
        _protect(record.sealed)
        return record
    for record in context.store.list(include_archived=True):
        if record.data.get("source") != "bundled":
            _protect(record.sealed)
            return record
    raise SpecError("there are no runs yet")


def _raise_plan_error(blockers: list[dict]) -> None:
    not_connected = next(
        (blocker for blocker in blockers if blocker["code"] == "not_connected"),
        None,
    )
    error_type = NotConnectedError if not_connected else SpecError
    error = error_type("; ".join(blocker["message"] for blocker in blockers))
    if not_connected and not_connected.get("fix"):
        error.fix = not_connected["fix"]
    raise error


def _raise_gate_failed(json_output: bool, message: str) -> None:
    """The result was already printed; the exit code alone carries the gate for JSON."""
    if json_output:
        raise typer.Exit(code=int(ExitCode.GATE_FAILED))
    raise GateFailed(message)


def _print_plan(payload: dict) -> None:
    typer.echo(f"ready: {'yes' if payload['ready'] else 'no'}")
    for blocker in payload["blockers"]:
        suffix = f" · fix: {blocker['fix']}" if blocker.get("fix") else ""
        typer.echo(f"blocker: {blocker['message']}{suffix}")
    request = payload["request"]
    suite = payload["suite"]
    typer.echo(f"suite: {suite['name'] if suite else request['suite']}")
    typer.echo(f"model: {request['model']}")
    typer.echo(f"engine: {request['engine']}")
    if request.get("grader"):
        typer.echo(f"grader: {request['grader']}")
    typer.echo(f"k: {request['k']}")
    typer.echo(f"scaffold: {request['scaffold']}")
    typer.echo(f"seed: {request['seed']}")
    if request.get("condition"):
        typer.echo(f"condition: {request['condition']}")
    typer.echo(f"scorer: {payload['scorer_version']}")


def _print_run_result(payload: dict) -> None:
    verdict = payload["verdict"]
    request = payload["request"]
    typer.echo(verdict["sentence"])
    typer.echo(
        f"pass^{request['k']} {verdict['pass_k_rate']:.0%} · "
        f"mean {verdict['mean_rate']:.0%}"
    )
    typer.echo(f"saved {payload['paths']['dir']}")
    typer.echo(f"next: evalogy report {payload['id']}")


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"evalogy {__version__}")
        raise typer.Exit()


@app.callback()
def _root(
    version: bool = typer.Option(
        False,
        "--version",
        is_eager=True,
        callback=_version_callback,
        help="Show the Evalogy version and exit.",
    ),
) -> None:
    pass


@app.command()
@_guard
def ui(
    port: int | None = typer.Option(None, "--port"),
    no_open: bool = typer.Option(False, "--no-open"),
    check: bool = typer.Option(False, "--check"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Launch the local UI or check that its API and packaged bundle are ready."""
    from evalogy.api.app import create_app, ui_dist

    if check:
        home = paths.home()
        checked_app = create_app(home=home)
        bundle_dir = ui_dist()
        bundle = bundle_dir / "index.html" if bundle_dir is not None else None
        env_file = checked_app.state.env_file
        payload = {
            "ok": bundle is not None,
            "api": "ok",
            "ui_bundle": str(bundle) if bundle is not None else None,
            "home": str(home),
            "env_file": str(env_file),
            "env_file_present": env_file.is_file(),
        }
        if json_output:
            _print_json(payload)
        else:
            typer.echo("api: ok")
            typer.echo(
                f"ui bundle: {bundle}"
                if bundle is not None
                else (
                    "ui bundle: MISSING — run `npm run build` in web/ "
                    "(a checkout) or reinstall the wheel"
                )
            )
            typer.echo(f"home: {home}")
            state = "present" if payload["env_file_present"] else "missing"
            typer.echo(f"env file: {env_file} ({state})")
        if bundle is None:
            raise typer.Exit(code=int(ExitCode.RUNTIME_ERROR))
        return

    selected_port = port if port is not None else int(os.environ.get("EVALOGY_API_PORT", "8000"))
    url = f"http://127.0.0.1:{selected_port}"
    typer.echo(f"Evalogy UI: {url}  (Ctrl-C to stop)")
    if not no_open:
        timer = threading.Timer(1.0, webbrowser.open, args=(url,))
        timer.daemon = True
        timer.start()

    import uvicorn

    uvicorn.run(
        "evalogy.api.app:create_app",
        factory=True,
        host="127.0.0.1",
        port=selected_port,
        log_level="warning",
    )


@app.command()
@_guard
def guide(
    topic: str | None = typer.Argument(None, metavar="TOPIC"),
    list_topics: bool = typer.Option(False, "--list"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Read short guidance for running and understanding Evalogy."""
    from evalogy import guide as guide_module

    if list_topics:
        available = guide_module.topics()
        if json_output:
            _print_json({"ok": True, "topics": available})
        else:
            for item in available:
                typer.echo(f"{item['name']} — {item['summary']}")
        return

    selected = topic or "start"
    content = guide_module.text(selected)
    if json_output:
        _print_json({"ok": True, "topic": selected, "text": content})
    else:
        typer.echo(content, nl=False)


def _validate_new_suite_name(name: str) -> None:
    from evalogy.catalog import BUILTIN_SUITES, SUITE_ALIASES

    reserved = {*BUILTIN_SUITES, *SUITE_ALIASES}
    if not SAFE_NAME.fullmatch(name):
        raise SpecError("NAME must start with a letter or digit and use only letters, digits, '-' and '_'")
    if name in reserved:
        raise SpecError(f"suite name '{name}' is reserved for a builtin suite or alias")


@app.command("init")
@_guard
def init_suite(
    name: str = typer.Argument(..., metavar="NAME"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Create an editable suite from the starter authoring template."""
    from importlib import resources

    from evalogy.api import blueprint_store
    from evalogy.models import Blueprint

    _validate_new_suite_name(name)
    context = Context()
    try:
        if blueprint_store.exists(context.suites_dir, name):
            raise SpecError(f"suite '{name}' already exists")
        # save_blueprint() would happily mkdir(parents=True) a missing ~/.evalogy itself,
        # but at the process umask (e.g. 0755) rather than the 0700 every other code path
        # treats as this directory's invariant (see the same call in `connect`, which
        # later becomes a no-op once the directory already exists) — `init` can be the
        # very first command a new user runs, so it must harden the directory itself.
        paths.ensure_home()
        template_file = resources.files("evalogy.data").joinpath("templates", "suite.json")
        template = Blueprint.model_validate_json(template_file.read_text(encoding="utf-8"))
        blueprint_store.save_blueprint(context.suites_dir, name, template)
    except blueprint_store.BlueprintStoreError as exc:
        raise SpecError(str(exc)) from None

    output_path = context.suites_dir / f"{name}.json"
    if json_output:
        _print_json({"ok": True, "path": str(output_path), "name": name})
    else:
        typer.echo(str(output_path))
        typer.echo(f"next: edit it, then evalogy validate {name}")


def _suite_data(ref: str, context: Context) -> tuple[str, object, list[dict[str, str]]]:
    from evalogy.api import blueprint_store
    from evalogy.examples import ORGS

    path = Path(ref)
    name = path.stem
    if path.suffix != ".json":
        name = catalog_module.SUITE_ALIASES.get(ref, ref)
        org = catalog_module.BUILTIN_SUITES.get(name, {}).get("org", name)
        try:
            path = blueprint_store.blueprint_path(context.suites_dir, org)
        except blueprint_store.BlueprintStoreError as exc:
            raise SpecError(str(exc)) from None
        if not path.exists():
            if org in ORGS:
                return name, ORGS[org]().model_dump(by_alias=True), []
            raise SpecError(f"unknown suite '{ref}'")
    if not path.is_file():
        raise SpecError(f"suite file not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        _protect(sealed_identity(data))
        return name, data, []
    except json.JSONDecodeError as exc:
        return name, None, [{"location": f"line {exc.lineno} column {exc.colno}", "message": exc.msg}]
    except OSError as exc:
        raise SpecError(f"cannot read suite file: {path} ({exc})") from None


@app.command()
@_guard
def validate(
    ref: str = typer.Argument(..., metavar="REF"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Validate a builtin, saved, or file-based suite without model calls."""
    from evalogy.api import blueprint_store

    name, data, read_issues = _suite_data(ref, Context())
    issues = read_issues or blueprint_store.validate_blueprint(data)
    claims = data.get("claims", []) if isinstance(data, dict) else []
    probes = data.get("probes", []) if isinstance(data, dict) else []
    claim_count = len(claims) if isinstance(claims, list) else 0
    question_count = len(probes) if isinstance(probes, list) else 0
    payload = {
        "ok": not issues,
        "issues": issues,
        "questions": question_count,
        "claims": claim_count,
    }

    if sealed_identity(data):
        _sealed_output({"ok": not issues, "issues": len(issues), "questions": question_count, "claims": claim_count}, json_output)
        if issues:
            raise typer.Exit(code=int(ExitCode.SPEC_ERROR))
        return
    if json_output:
        _print_json(payload)
        if issues:
            raise typer.Exit(code=int(ExitCode.SPEC_ERROR))
        return
    if issues:
        for issue in issues:
            typer.echo(f"{issue['location'] or '<root>'}: {issue['message']}")
        raise SpecError("suite is not valid")
    typer.echo(f"ok: {name} ({question_count} questions, {claim_count} claims)")


@ontology_app.command("validate")
@_guard
def ontology_validate(
    path: Path = typer.Argument(..., metavar="PATH"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Validate an ontology directory and print its content digest."""
    from evalogy.ontology import load_ontology
    from evalogy.ontology.built import load_built

    sealed = _protect(organisation_is_sealed(path) or sealed_ontology(path))
    try:
        ontology = load_built(path).ontology if sealed and (path / "lineage.json").exists() else load_ontology(path)
    except ValueError as exc:
        raise SpecError(scrub_error(str(exc))) from None
    if sealed:
        return _sealed_output({"ok": True}, json_output)
    digest = ontology.digest()
    if json_output:
        _print_json({"ok": True, "digest": digest})
    else:
        typer.echo(f"ok: {digest}")


def _generation(path, seed, clean_instances, conflict_plan, noise, with_history, require_discriminating):
    from evalogy.ontology import load_ontology, read_document
    from evalogy.ontology.generate import validate_generation_support
    from evalogy.ontology.instances import (
        ConflictPlan,
        draw_organisation,
        load_clean_instances,
    )
    from evalogy.ontology.inventory import non_discriminating_rules
    from evalogy.ontology.noise import Noise

    try:
        ontology = load_ontology(path)
        validate_generation_support(ontology)
        structure = ontology.structure
        salt = None
        plan = None
        if conflict_plan is not None:
            if clean_instances is None or seed is not None:
                raise SpecError("--conflict-plan requires --clean-instances and excludes --seed")
            plan = ConflictPlan.model_validate(read_document(conflict_plan))
        if with_history and seed is None:
            raise SpecError("--with-history requires --seed")
        if clean_instances is not None and seed is None:
            clean = load_clean_instances(clean_instances, structure, plan)
        elif seed is not None and clean_instances is None:
            clean, plan, salt = draw_organisation(ontology, int(seed), with_history=with_history)
        else:
            raise SpecError("supply exactly one of --seed and --clean-instances")
        lacking = non_discriminating_rules(ontology, clean, plan)
        if require_discriminating and lacking:
            raise SpecError("no discriminating probe for named-source rules: " + ", ".join(lacking))
        if noise not in ("0", "1", "2", "3"):
            raise SpecError("--noise must be 0, 1, 2 or 3")
        settings = Noise(level=int(noise), seed=int(seed) if seed is not None else None) if noise != "0" else None
        return ontology, clean, plan, salt, settings, lacking
    except ValueError as exc:
        raise SpecError(scrub_error(str(exc))) from None


@ontology_app.command("commit")
@_guard
def ontology_commit(
    path: Path = typer.Argument(..., metavar="PATH"),
    out: Path = typer.Option(..., "--out"),
    seed: str | None = typer.Option(None, "--seed"),
    clean_instances: Path | None = typer.Option(None, "--clean-instances"),
    conflict_plan: Path | None = typer.Option(None, "--conflict-plan"),
    noise: str = typer.Option("0", "--noise", metavar="LEVEL", help="Cumulative raw record noise level (0 to 3)."),
    with_history: bool = typer.Option(False, "--with-history", help="Draw a dated change of value with --seed."),
    require_discriminating: bool = typer.Option(False, "--require-discriminating"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Write a private replay protocol and publish its commitment."""
    from evalogy.ontology.protocol import Protocol

    _protect(True)
    ontology, clean, plan, salt, _, _ = _generation(
        path, seed, clean_instances, conflict_plan, noise, with_history, require_discriminating)
    document = Protocol.create(ontology, clean, plan, int(seed) if seed is not None else None, salt, int(noise), with_history)
    try:
        private_write(out, document.canonical())
    except OSError:
        raise SpecError("protocol output must be a new file") from None
    _print_digest(document.digest(), json_output)


def _verify_protocol(path: Path, digest: str, organisation: Path | None):
    from evalogy.ontology.protocol import Protocol

    try:
        document = Protocol.load(path)
        document.verify(digest, organisation, scratch_parent=organisation.resolve().parent if organisation else path.resolve().parent)
        return document
    except (ValueError, OSError):
        raise SpecError("protocol verification failed") from None


@ontology_app.command("verify-commitment")
@_guard
def ontology_verify_commitment(digest: str, protocol: Path, organisation: Path | None = typer.Argument(None),
                               json_output: bool = typer.Option(False, "--json")) -> None:
    """Replay a revealed protocol and optionally compare the entire organisation."""
    _protect(True)
    _verify_protocol(protocol, digest, organisation)
    _print_digest(digest, json_output, verified=True)


@ontology_app.command("unseal")
@_guard
def ontology_unseal(organisation: Path, protocol: Path = typer.Option(..., "--protocol"),
                    json_output: bool = typer.Option(False, "--json")) -> None:
    """Record the reveal of a committed organisation."""
    from evalogy.ontology.formats import canonical_bytes
    from evalogy.ontology.protocol import Protocol

    _protect(True)
    try:
        digest = Protocol.load(organisation / "private/protocol.json").digest()
        document = _verify_protocol(protocol, digest, organisation)
        reveal = organisation / "private/reveal.json"
        if not reveal.exists():
            private_write(reveal, canonical_bytes(document.nonce))
    except (ValueError, OSError, KeyError):
        raise SpecError("organisation reveal failed") from None
    _print_digest(digest, json_output, verified=True)


@ontology_app.command("generate")
@_guard
def ontology_generate(
    path: Path = typer.Argument(..., metavar="PATH"),
    out: Path = typer.Option(..., "--out"),
    seed: str | None = typer.Option(None, "--seed"),
    clean_instances: Path | None = typer.Option(None, "--clean-instances"),
    conflict_plan: Path | None = typer.Option(None, "--conflict-plan"),
    noise: str = typer.Option("0", "--noise", metavar="LEVEL", help="Cumulative raw record noise level (0 to 3)."),
    with_history: bool = typer.Option(False, "--with-history", help="Draw a dated change of value with --seed."),
    require_discriminating: bool = typer.Option(False, "--require-discriminating"),
    sealed: bool = typer.Option(False, "--sealed"),
    protocol: Path | None = typer.Option(None, "--protocol"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Generate a synthetic organisation and print its artifact digests."""
    from evalogy.ontology.generate import write_organisation
    from evalogy.ontology.protocol import Protocol

    sealed = sealed or sealed_ontology(path) or any(
        organisation_is_sealed(source.resolve().parent.parent)
        for source in (clean_instances, conflict_plan) if source is not None
    )
    _protect(sealed or protocol is not None)
    ontology, clean, plan, salt, settings, lacking = _generation(
        path, seed, clean_instances, conflict_plan, noise, with_history, require_discriminating)
    try:
        committed = None
        if protocol is not None and not sealed:
            raise SpecError("--protocol requires --sealed")
        if sealed:
            supplied = Protocol.load(protocol) if protocol is not None else None
            committed = Protocol.create(ontology, clean, plan, int(seed) if seed is not None else None, salt,
                                        int(noise), with_history, supplied.nonce if supplied else None)
            if supplied and supplied.digest() != committed.digest():
                raise SpecError("generation inputs differ from the commitment")
        digests = write_organisation(out, ontology, clean, plan, salt=salt, noise=settings,
                                     protocol=committed.canonical() if committed else None)
    except ValueError as exc:
        raise SpecError(scrub_error(str(exc))) from None
    if sealed:
        return _sealed_output({"ok": True, "organisation_digest": digests["organisation"],
                               "non_discriminating_rules": len(lacking)}, json_output, protocol=out / "private/protocol.json")
    if json_output:
        _print_json({"ok": True, "digests": digests, "non_discriminating_rules": lacking})
    else:
        typer.echo("Named-source rules without a discriminating probe: " + (", ".join(lacking) or "none"))
        for name, digest in digests.items():
            typer.echo(f"{name}: {digest}")


@ontology_app.command("build")
@_guard
def ontology_build(
    raw: Path = typer.Argument(..., metavar="RAW"),
    model: str = typer.Option(..., "--model"),
    out: Path = typer.Option(..., "--out", metavar="DIR"),
    quantisation: str | None = typer.Option(None, "--quantisation"),
    server: str | None = typer.Option(None, "--server"),
    context_window: int | None = typer.Option(None, "--context-window", metavar="TOKENS"),
    message_limit: int = typer.Option(40, "--message-limit"),
    token_limit: int = typer.Option(100_000, "--token-limit"),
    time_limit: int = typer.Option(600, "--time-limit", metavar="SECONDS"),
    dry_run: bool = typer.Option(False, "--dry-run"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Build an ontology with lineage from an organisation's raw directory."""
    from evalogy.ontology.build import build

    sealed = _protect(raw_is_sealed(raw) or organisation_is_sealed(raw.resolve().parent))
    if sealed and not raw_is_sealed(raw):
        raise SpecError("sealed raw directory is missing its marker")
    if not dry_run:
        load_dotenv(paths.env_file(), interpolate=False, override=False)
    try:
        result = build(raw, out, model=model, quantisation=quantisation, server=server,
                       context_window=context_window, messages=message_limit, tokens=token_limit,
                       seconds=time_limit, dry_run=dry_run)
    except (ValueError, OSError) as exc:
        raise SpecError(scrub_error(str(exc))) from None
    sealed = _protect(sealed or result.get("sealed") is True)
    if not dry_run and not result["ok"]:
        error = EvalogyError if result["status"] in ("transport_error", "no_submission", "limit_reached") else SpecError
        raise error(result["reason"])
    if sealed:
        protocol = raw.resolve().parent / "private/protocol.json"
        fields = ["ready", "ok", "corpus_counts", "attempts"]
        if protocol.is_file():
            fields.extend(("corpus_sha256", "built_sha256", "prompt_sha256"))
        return _sealed_output({key: result[key] for key in fields if key in result}, json_output,
                              protocol=protocol if protocol.is_file() else None)
    if json_output:
        _print_json(result)
    else:
        typer.echo(json.dumps(result, indent=2))


@ontology_app.command("compare")
@_guard
def ontology_compare(
    reference: Path = typer.Argument(..., metavar="REFERENCE"),
    organisation: Path = typer.Argument(..., metavar="ORGANISATION"),
    built: Path = typer.Argument(..., metavar="BUILT"),
    threshold: str | None = typer.Option(None, "--threshold"),
    margin: str | None = typer.Option(None, "--margin"),
    calibration: Path | None = typer.Option(None, "--calibration", metavar="FILE",
                                            help="Take threshold and margin from an `ontology calibrate` file."),
    out: Path | None = typer.Option(None, "--out"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Measure the reference elements recovered by a built ontology."""
    from fractions import Fraction

    from evalogy.ontology import load_ontology
    from evalogy.ontology.built import load_built
    from evalogy.ontology.calibration import load_calibration
    from evalogy.ontology.comparison import compare_ontologies
    from evalogy.ontology.organisation import verify_organisation

    sealed = _protect(organisation_is_sealed(organisation) or sealed_ontology(built) or sealed_ontology(reference))
    if calibration is not None and (threshold is not None or margin is not None):
        raise SpecError("--calibration excludes --threshold and --margin")
    if calibration is None and (threshold is None or margin is None):
        raise SpecError("supply --threshold and --margin, or --calibration")
    try:
        ontology = load_ontology(reference)
        if calibration is not None:
            values = load_calibration(calibration)
            if values.reference_digest != ontology.digest():
                raise ValueError("the calibration file was made for a different reference ontology")
            threshold, margin = values.tau, values.mu
        assert threshold is not None and margin is not None
        t, m = Fraction(threshold), Fraction(margin)
        org = verify_organisation(ontology, organisation)
        report = compare_ontologies(ontology, org, load_built(built), threshold=t, margin=m)
        if sealed:
            fields = {"ok", "layers", "kinds"}
            protocol = organisation / "private/protocol.json"
            if org.sealed:
                fields.update(("reference_digest", "organisation_digest"))
            return _sealed_output(report.model_dump(include=fields), json_output, out,
                                  protocol=protocol if org.sealed else None)
        if out is not None:
            with out.open("x", encoding="utf-8") as stream:
                stream.write(report.model_dump_json(indent=2) + "\n")
    except FileExistsError:
        raise SpecError("comparison output must be a new file") from None
    except (ValueError, ZeroDivisionError, OSError) as exc:
        raise SpecError(scrub_error(str(exc))) from None
    if json_output:
        _print_json(report.model_dump())
    else:
        typer.echo(report.render())


@ontology_app.command("calibrate")
@_guard
def ontology_calibrate(
    reference: Path = typer.Argument(..., metavar="REFERENCE"),
    seeds: str = typer.Option(..., "--seeds", metavar="LIST", help="Calibration seeds, e.g. 101,102 or 100-103."),
    fractions: str = typer.Option("0.1,0.25,0.5", "--fractions", metavar="LIST",
                                  help="Fractions of each element's evidence units to remove."),
    exclude_seeds: str | None = typer.Option(None, "--exclude-seeds", metavar="LIST",
                                             help="Study seeds that no calibration seed may share."),
    out: Path = typer.Option(..., "--out"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Calibrate the comparison threshold and margin on organisations generated from other seeds."""
    from fractions import Fraction

    from evalogy.ontology import load_ontology
    from evalogy.ontology.calibration import calibrate, parse_seeds

    if sealed_ontology(reference):
        raise SpecError("calibration needs an open reference ontology")
    try:
        result = calibrate(load_ontology(reference), reference, parse_seeds(seeds),
                           tuple(Fraction(f) for f in fractions.split(",")),
                           frozenset(parse_seeds(exclude_seeds)) if exclude_seeds else frozenset())
        with out.open("x", encoding="utf-8") as stream:
            stream.write(result.canonical())
    except FileExistsError:
        raise SpecError("calibration output must be a new file") from None
    except (ValueError, ZeroDivisionError, OSError) as exc:
        raise SpecError(scrub_error(str(exc))) from None
    if json_output:
        _print_json(result.model_dump())
    else:
        typer.echo(f"threshold {result.tau}, margin {result.mu}, balanced accuracy {result.balanced_accuracy_value:.4f}"
                   + ("" if result.mu_attained else " (no margin removes every split and merge)"))


@ontology_app.command("derive")
@_guard
def ontology_derive(
    path: Path = typer.Argument(..., metavar="ONTOLOGY"),
    organisation: Path = typer.Argument(..., metavar="ORGANISATION"),
    out: Path = typer.Option(..., "--out"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Write the derived blueprint and print its content digest and probe counts."""
    from collections import Counter
    from hashlib import sha256
    from tempfile import TemporaryDirectory

    from evalogy.ontology import load_ontology
    from evalogy.ontology.derive import derive_with_inventory
    from evalogy.ontology.formats import canonical_bytes
    from evalogy.ontology.inventory import LOOKUP_NO_LINK
    from evalogy.ontology.levels import level, load_level_table

    sealed = _protect(organisation_is_sealed(organisation) or sealed_ontology(path))
    if out.parent.resolve() == paths.suites_dir() and out.suffix == ".json":
        _validate_new_suite_name(out.stem)
        paths.ensure_home()
    try:
        suite, skipped, inventory = derive_with_inventory(load_ontology(path), organisation)
        sealed = _protect(sealed or bool(suite.derivation and suite.derivation.sealed))
        table = load_level_table()
        levels = Counter()
        family_levels = {LOOKUP_NO_LINK: Counter()}
        for probe in suite.probes:
            number = level(probe, table)
            levels[number] += 1
            if probe.family is not None:
                family_levels.setdefault(probe.family, Counter())[number] += 1
        data = canonical_bytes(suite.model_dump(mode="json", by_alias=True))
        out.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=out.parent) as stage:
            staged = Path(stage) / "suite.json"
            write = private_write if sealed else Path.write_bytes
            write(staged, data)
            coverage = out.with_suffix(".coverage")
            staged_inventory = Path(stage) / "inventory"
            write(staged_inventory, canonical_bytes(inventory.model_dump()))
            coverage.hardlink_to(staged_inventory)
            try:
                out.hardlink_to(staged)
            except OSError:
                coverage.unlink()
                raise
    except FileExistsError:
        raise SpecError("suite output and coverage inventory must be new files") from None
    except ValueError as exc:
        raise SpecError(scrub_error(str(exc))) from None
    digest = sha256(data).hexdigest()
    counts = {family: sum(row.values()) for family, row in family_levels.items()}
    if sealed:
        return _sealed_output({"ok": True, "digest": digest, "counts": counts, "counts_by_level": dict(levels),
                               "skipped_objects": skipped}, json_output, protocol=organisation / "private/protocol.json")
    if json_output:
        _print_json({"ok": True, "digest": digest, "counts": counts, "skipped_objects": skipped,
                     "level_table_version": table.version, "counts_by_level": dict(sorted(levels.items())),
                     "counts_by_family_and_level": family_levels, "inventory": inventory.model_dump()})
    else:
        typer.echo(f"digest: {digest}")
        for family, count in counts.items():
            breakdown = ", ".join(f"level {n}: {v}" for n, v in sorted(family_levels[family].items()))
            typer.echo(f"{family}: {count}" + (f" ({breakdown})" if breakdown else ""))
        typer.echo(f"Level table version: {table.version}")
        for number, count in sorted(levels.items()):
            typer.echo(f"Level {number}: {count}")
        typer.echo(f"skipped objects: {skipped}")
        for element, row in inventory.elements.items():
            families = ", ".join(f"{f} {n}" for f, n in sorted(row.probes_by_family.items())) or "0 probes"
            omitted = {**row.excluded, **row.excluded_targets}
            for day, reasons in row.dated_exclusions.items():
                omitted.update({f"{day} {reason}": ids for reason, ids in reasons.items()})
            exclusions = "; ".join(f"{r} {', '.join(ids)}" for r, ids in sorted(omitted.items()))
            typer.echo(f"{element}: {row.eligible} eligible, {families}" + (f"; {exclusions}" if exclusions else ""))
            if row.probe_ids:
                typer.echo("  " + ", ".join(row.probe_ids))
        counts = inventory.discrimination
        typer.echo(f"Resolved winners different from every most recent value: {counts.winner_not_most_recent}")
        typer.echo(f"Resolved winners different from the first source: {counts.winner_not_first_source}")
        typer.echo(f"Refusals: {counts.refusals}")
        mixed = sorted(p for p, both in counts.answer_and_refusal.items() if both)
        typer.echo("Properties with both an answer and a refusal: " + (", ".join(mixed) or "none"))
        for rule, count in sorted(counts.older_wins_by_rule.items()):
            if count == 0:
                typer.echo(f"rule {rule} cannot be told from: always take the most recent value")


@ontology_app.command("baselines")
@_guard
def ontology_baselines(
    suite: str = typer.Argument(..., metavar="SUITE"),
    out: Path | None = typer.Option(None, "--out"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Score fixed strategies on a derived suite without a model."""
    from evalogy.evals.baselines import baseline_report, render_baselines
    from evalogy.models import Blueprint

    _, data, issues = _suite_data(suite, Context())
    if issues:
        raise SpecError(issues[0]["message"])
    try:
        payload = baseline_report(Blueprint.model_validate(data))
    except ValueError as exc:
        raise SpecError(scrub_error(str(exc))) from None
    if not payload["ok"]:
        failed = ", ".join(payload["strategies"]["rule_follower"]["failures"])
        payload["error"] = _error_payload(SpecError(f"suite or scorer defect: rule_follower failed on {failed}"))["error"]
    if sealed_identity(data):
        strategies = {name: {"passed": row["passed"], "total": row["total"]} for name, row in payload["strategies"].items()}
        _sealed_output({"ok": payload["ok"], "strategies": strategies}, json_output, out)
        if not payload["ok"]:
            raise typer.Exit(code=int(ExitCode.SPEC_ERROR))
        return
    if out is not None:
        try:
            with out.open("x", encoding="utf-8") as stream:
                stream.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        except FileExistsError:
            raise SpecError("baseline output must be a new file") from None
    if json_output:
        _print_json(payload)
    else:
        typer.echo(render_baselines(payload))
    if not payload["ok"]:
        raise typer.Exit(code=int(ExitCode.SPEC_ERROR))


@ontology_app.command("ablate")
@_guard
def ontology_ablate(
    path: Path = typer.Argument(..., metavar="ONTOLOGY"),
    suite: Path = typer.Argument(..., metavar="SUITE"),
    baselines: Path = typer.Argument(..., metavar="BASELINES"),
    classes: list[str] = typer.Option(..., "--class", metavar="NAME"),
    out: Path | None = typer.Option(None, "--out"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Measure lost baseline detections when whole element classes are removed."""
    from evalogy.models import Blueprint
    from evalogy.ontology import load_ontology
    from evalogy.ontology.ablation import class_ablation

    try:
        data = json.loads(suite.read_bytes())
        if _protect(sealed_identity(data) or sealed_ontology(path)):
            raise SpecError("class ablation requires an unsealed suite and ontology")
        payload = class_ablation(load_ontology(path), Blueprint.model_validate(data), suite.stem,
                                 json.loads(baselines.read_bytes()), classes)
        if out is not None:
            with out.open("x", encoding="utf-8") as stream:
                stream.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    except FileExistsError:
        raise SpecError("ablation output must be a new file") from None
    except (ValueError, OSError) as exc:
        raise SpecError(scrub_error(str(exc))) from None
    if json_output:
        _print_json(payload)
    else:
        typer.echo("class\tstrategy\tremoved\tkept\tfailures\tlost\tp\tq")
        for row in payload["rows"]:
            if row["status"] == "not_evaluable":
                typer.echo(f"{row['class']}\tnot_evaluable\t0\t{row['kept']}\t-\t-\t-\t-")
            for cell in row["cells"]:
                typer.echo(f"{row['class']}\t{cell['strategy']}\t{row['removed_probes']}\t{row['kept']}\t"
                           f"{cell['failures']}\t{cell['lost']}\t{cell['p']:.4g}\t{cell['q']:.4g}")
        if payload["excluded_strategies"]:
            typer.echo("Excluded strategies: " + ", ".join(payload["excluded_strategies"]))


@ontology_app.command("reduce")
@_guard
def ontology_reduce(
    ref: str = typer.Argument(..., metavar="RUN"),
    path: Path = typer.Argument(..., metavar="ONTOLOGY"),
    remove: list[str] = typer.Option([], "--remove", metavar="ELEMENT"),
    stale_as_of: list[str] = typer.Option([], "--stale-as-of", metavar="DATE"),
    build: Path | None = typer.Option(None, "--build", metavar="DIR"),
    organisation: Path | None = typer.Option(None, "--organisation", metavar="ORG"),
    threshold: str | None = typer.Option(None, "--threshold"),
    margin: str | None = typer.Option(None, "--margin"),
    each_element: bool = typer.Option(False, "--each-element"),
    control_draws: str | None = typer.Option(None, "--control-draws", metavar="N"),
    control_seed: str | None = typer.Option(None, "--control-seed", metavar="S"),
    pass_bar: str | None = typer.Option(None, "--pass-bar", metavar="FLOAT"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Measure detections lost when a removal restricts the reference suite."""
    from fractions import Fraction

    from evalogy.ontology import load_ontology
    from evalogy.ontology.reduction import removable_elements
    from evalogy.report.restricted import BuildRestriction, compare_suites, render_restrictions

    context = Context()
    try:
        run = _record_for_ref(context, ref)
    except SpecError as exc:
        run_error = exc
        run = None
    sealed = _protect(bool(run and run.sealed) or sealed_ontology(path) or (organisation is not None and organisation_is_sealed(organisation))
                      or (build is not None and build_is_sealed(build)))
    restriction = None
    if build is not None:
        if remove or each_element or stale_as_of:
            raise SpecError("--build excludes --remove, --each-element and --stale-as-of")
        if organisation is None or threshold is None or margin is None:
            raise SpecError("--build requires --organisation, --threshold and --margin")
        try:
            restriction = BuildRestriction(build, organisation, Fraction(threshold), Fraction(margin))
        except (ValueError, ZeroDivisionError):
            raise SpecError("--threshold and --margin must be rational numbers") from None
    elif any(option is not None for option in (organisation, threshold, margin)):
        raise SpecError("--organisation, --threshold and --margin require --build")
    if remove and each_element:
        raise SpecError("supply exactly one of --remove ELEMENT (repeatable) and --each-element")
    if not (remove or each_element or stale_as_of or restriction):
        raise SpecError("supply --remove ELEMENT, --each-element, --stale-as-of DATE or --build DIR")
    try:
        stale_dates = tuple(parse_calendar_date(value) for value in stale_as_of)
    except ValueError as exc:
        raise SpecError(f"--stale-as-of: {exc}") from None
    if control_draws is None or control_seed is None:
        raise SpecError("the control requires both --control-draws and --control-seed")
    try:
        draws, seed = int(control_draws), int(control_seed)
    except ValueError:
        raise SpecError("--control-draws and --control-seed must be integers") from None
    if draws <= 0:
        raise SpecError("--control-draws must be positive")
    try:
        bar = float(pass_bar) if pass_bar is not None else None
    except ValueError:
        raise SpecError("--pass-bar must be a rate between 0 and 1") from None
    if bar is not None and not 0 <= bar <= 1:
        raise SpecError("--pass-bar must be a rate between 0 and 1")
    if run is None:
        raise run_error
    try:
        ontology = load_ontology(path)
        elements = sorted(removable_elements(ontology)) if each_element else remove
        payload = compare_suites(context.store.analysis_input(run), context.suites_dir, ontology, elements, draws, seed, bar, stale_dates, build=restriction)
    except (ValueError, OSError, ReportError) as exc:
        raise SpecError(scrub_error(str(exc))) from None
    if sealed:
        return _sealed_output({"ok": True, "removals": [
            {"excluded_count": row["excluded_count"], "detections_lost": row["detections_lost"]}
            for row in payload["removals"]]}, json_output)
    if json_output:
        _print_json(payload)
    else:
        typer.echo(render_restrictions(payload))


def _leaderboard_error(message: str) -> None:
    typer.echo(message, err=True)
    raise typer.Exit(code=2)


def _emit_leaderboard(text: str, out: Path | None) -> None:
    if out is not None:
        out.write_text(text, encoding="utf-8")
    elif text.endswith("\n"):
        sys.stdout.write(text)
    else:
        typer.echo(text)


def _read_manifest(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except (FileNotFoundError, OSError, ValueError) as exc:
        _leaderboard_error(f"cannot read manifest: {path} ({scrub_error(str(exc))})")


def _find_repo_root(start: Path) -> Path:
    original = Path(os.path.abspath(start))
    directory = original
    while True:
        if (directory / ".git").exists():
            return directory
        if directory.parent == directory:
            return original
        directory = directory.parent


def _manifest_logs(manifest: dict, path: Path) -> list[Path]:
    root = _find_repo_root(path.absolute().parent)
    logs = []
    for row in manifest.get("rows", []):
        log = row.get("log") if isinstance(row, dict) else None
        name = log.get("path") if isinstance(log, dict) else None
        if isinstance(name, str) and _is_safe_repo_relative_path(name):
            logs.append(root / name)
    return logs


def _sealed_leaderboard(logs: list[Path]) -> bool:
    from evalogy.report.log_adapter import sealed_log_counts

    for path in logs:
        try:
            if path.is_file() and sealed_log_counts(path) is not None:
                return _protect(True)
        except (OSError, ValueError):
            continue
    return False


def _read_leaderboard_reports(logs: list[Path]) -> list[dict]:
    from evalogy.report.log_adapter import read_log

    if _sealed_leaderboard(logs):
        return []
    reports = []
    for path in logs:
        try:
            log = read_log(path)
            if _protect(sealed_log(log.eval.metadata)):
                return []
            reports.append(report_to_dict(log))
        except (FileNotFoundError, OSError, ValueError) as exc:
            _leaderboard_error(f"cannot read log: {path} ({scrub_error(str(exc))})")
        except ReportError as exc:
            _leaderboard_error(scrub_error(str(exc)))
    return reports


def _verify_leaderboard(manifest: dict, manifest_path: Path) -> int:
    """Re-derive every backed row and preserve the manifest tool's 0/2 contract."""
    from evalogy.report.log_adapter import read_log

    repo_root = _find_repo_root(Path(os.path.dirname(os.path.abspath(manifest_path))))
    rows = manifest.get("rows", [])
    backed, unbacked, failures = 0, 0, []
    for row in rows:
        log = row.get("log")
        label = row.get("label") or row.get("model") or "?"
        if log is None:
            unbacked += 1
            continue
        path = log.get("path") if isinstance(log, dict) else None
        sha = log.get("sha256") if isinstance(log, dict) else None
        if not path or not sha or not _is_safe_repo_relative_path(path):
            failures.append(f"{label}: malformed or unsafe log reference ({path!r})")
            continue
        absolute_path = repo_root / path
        if not absolute_path.is_file():
            failures.append(f"{label}: committed log not found at {path}")
            continue
        if _sha256_file(str(absolute_path)) != sha:
            failures.append(f"{label}: sha256 does not match the committed {path}")
            continue
        try:
            evaluation = read_log(absolute_path)
            _protect(sealed_log(evaluation.eval.metadata))
            derived = extract_rows([report_to_dict(evaluation)])[0]
        except (ReportError, ValueError, OSError) as exc:
            failures.append(f"{label}: cannot re-derive from {path} ({exc})")
            continue
        mismatches = row_metric_mismatches(row, derived)
        if mismatches:
            failures.append(f"{label}: {path} does not reproduce {', '.join(mismatches)}")
            continue
        backed += 1
    summary = (
        f"verified {backed}/{len(rows)} rows against a committed log; "
        f"{unbacked} unbacked (log: null)"
    )
    if failures:
        for failure in failures:
            typer.echo(f"FAIL {failure}", err=True)
        typer.echo(summary, err=True)
        return 2
    typer.echo(summary)
    return 0


@leaderboard_app.command("render")
@_guard
def leaderboard_render(
    logs: list[Path] | None = typer.Argument(None, metavar="LOGS..."),
    manifest: Path | None = typer.Option(None, "--manifest"),
    label: list[str] | None = typer.Option(None, "--label"),
    note: list[str] | None = typer.Option(None, "--note"),
    out: Path | None = typer.Option(None, "--out", "-o"),
    title: str | None = typer.Option(None, "--title"),
) -> None:
    """Render a leaderboard manifest or one or more evaluation logs as Markdown."""
    if manifest is not None:
        loaded = _read_manifest(manifest)
        if _sealed_leaderboard(_manifest_logs(loaded, manifest)):
            return _sealed_output({"rows": len(loaded["rows"])}, False, out)
        rendered_manifest = {**loaded, "title": title} if title is not None else loaded
        try:
            rendered = render_manifest(rendered_manifest)
        except (ValueError, KeyError) as exc:
            _leaderboard_error(str(exc))
        _emit_leaderboard(rendered, out)
        return
    if not logs:
        _leaderboard_error("provide one or more .eval logs, or --manifest <file>")
    reports = _read_leaderboard_reports(logs)
    if _private_output.get():
        return _sealed_output({"logs": len(logs)}, False, out)
    try:
        rendered = render_leaderboard(
            reports,
            labels=label or [],
            notes=note or [],
            title=title,
        )
    except ValueError as exc:
        _leaderboard_error(str(exc))
    _emit_leaderboard(rendered, out)


@leaderboard_app.command("extract")
@_guard
def leaderboard_extract(
    logs: list[Path] | None = typer.Argument(None, metavar="LOGS..."),
    label: list[str] | None = typer.Option(None, "--label"),
    note: list[str] | None = typer.Option(None, "--note"),
    out: Path | None = typer.Option(None, "--out", "-o"),
) -> None:
    """Extract manifest rows from one or more committed evaluation logs (prints JSON
    rows to paste into docs/leaderboard.rows.json; stamps are repo-relative to cwd)."""
    if not logs:
        _leaderboard_error("provide one or more .eval logs")
    reports = _read_leaderboard_reports(logs)
    if _private_output.get():
        return _sealed_output({"logs": len(logs)}, False, out)
    repo_root = _find_repo_root(Path.cwd())
    rows = extract_rows(reports, labels=label or [], notes=note or [])
    for index, row in enumerate(rows):
        log_path = logs[index]
        try:
            relative_path = _repo_relative(os.path.abspath(log_path), str(repo_root))
        except ValueError as exc:
            _leaderboard_error(str(exc))
        row["log"] = {
            "path": relative_path,
            "sha256": _sha256_file(str(log_path)),
        }
    _emit_leaderboard(json.dumps(rows, indent=2), out)


@leaderboard_app.command("verify")
@_guard
def leaderboard_verify(
    manifest: Path | None = typer.Option(None, "--manifest"),
) -> None:
    """Verify every log-backed row in a leaderboard manifest."""
    if manifest is None:
        _leaderboard_error("--verify requires --manifest <file>")
    data = _read_manifest(manifest)
    sealed = _sealed_leaderboard(_manifest_logs(data, manifest))
    result = _verify_leaderboard(data, manifest)
    if sealed or _private_output.get():
        _sealed_output({"rows": len(data["rows"]), "ok": result == 0}, False)
    if result:
        raise typer.Exit(code=result)


@app.command()
@_guard
def run(
    model: str = typer.Option(..., "--model"),
    suite: str = typer.Option("starter", "--suite"),
    engine: EngineOption = typer.Option(EngineOption.deterministic, "--engine"),
    grader: str | None = typer.Option(None, "--grader"),
    k: int = typer.Option(3, "--k"),
    scaffold: str = typer.Option("baseline", "--scaffold"),
    condition: list[str] | None = typer.Option(None, "--condition", help="Derived suite condition: none (default), scaffold, ontology, or text (the ontology as plain prose)."),
    ontology: Path | None = typer.Option(None, "--ontology", metavar="DIR"),
    quantisation: str | None = typer.Option(None, "--quantisation"),
    server: str | None = typer.Option(None, "--server"),
    context_window: int | None = typer.Option(None, "--context-window", metavar="TOKENS"),
    seed: int = typer.Option(0, "--seed"),
    min_pass_k: float | None = typer.Option(None, "--min-pass-k"),
    dry_run: bool = typer.Option(False, "--dry-run"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Plan and execute a reliability evaluation."""
    context = Context()
    sealed = _protect(sealed_ontology(ontology) or catalog_module.sealed_suite(suite, context.suites_dir))
    if condition and len(condition) > 1:
        raise SpecError("choose exactly one condition")
    if min_pass_k is not None and not 0 <= min_pass_k <= 1:
        raise SpecError("--min-pass-k must be between 0 and 1")
    spec = {
        "suite": suite,
        "model": model,
        "engine": engine.value,
        "grader": grader,
        "k": k,
        "scaffold": scaffold,
        "condition": condition[0] if condition else None,
        "ontology": str(ontology) if ontology is not None else None,
        "quantisation": quantisation,
        "server": server,
        "context_window": context_window,
        "seed": seed,
    }
    with private_execution(context.home) if sealed else nullcontext():
        run_plan = plan(spec, env=os.environ, suites_dir=context.suites_dir, sealed=sealed)
    if dry_run:
        if sealed:
            row = run_plan["suite"] or {}
            return _sealed_output({"ready": run_plan["ready"], "blockers": len(run_plan["blockers"]),
                                   "questions": row.get("questions", 0), "claims": row.get("claims", 0)}, json_output)
        if json_output:
            _print_json(run_plan)
        else:
            _print_plan(run_plan)
        return

    if not run_plan["ready"]:
        _raise_plan_error(run_plan["blockers"])

    request = run_plan["request"]
    record = context.store.create(request, sealed=sealed)
    typer.echo(
        f"running {request['suite']} on {request['model']} — {request['k']} repeats, "
        "this can take a few minutes…",
        err=True,
    )
    with private_execution(Path(record.dir)) if sealed else nullcontext():
        executed_payload = execute(
            record,
            request,
            store=context.store,
            suites_dir=context.suites_dir,
            env=os.environ,
        )
    # execute() already built and returned the payload for this record; only rebuild it
    # (a second store.get() + report/receipt read) when a --min-pass-k gate needs to be
    # folded in, since execute()'s own payload never carries one.
    payload = (
        run_result_payload(context.store.get(record.id), min_pass_k=min_pass_k)
        if min_pass_k is not None
        else executed_payload
    )
    if payload.get("sealed"):
        _sealed_output(payload, json_output)
        if not payload["ok"]:
            raise typer.Exit(code=int(ExitCode.RUNTIME_ERROR))
        counts = payload["counts"]
        if min_pass_k is not None and counts["passed_probes"] < min_pass_k * counts["probes"]:
            raise typer.Exit(code=int(ExitCode.GATE_FAILED))
        return
    if payload["status"] != "completed":
        if json_output:  # the payload is the error report; exit code says the rest
            _print_json(payload)
            raise typer.Exit(code=int(ExitCode.RUNTIME_ERROR))
        raise EvalogyError(payload["error"] or "run failed")

    if json_output:
        _print_json(payload)
    else:
        _print_run_result(payload)

    gate = payload.get("gate")
    if gate is not None and not gate["passed"]:
        verdict = payload["verdict"]
        _raise_gate_failed(
            json_output,
            f"pass^{request['k']} {verdict['pass_k_rate']:.0%} is below "
            f"--min-pass-k {min_pass_k:.0%}",
        )


@app.command()
@_guard
def report(
    ref: str = typer.Argument("latest", metavar="REF"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Render a stored run or an Inspect .eval log."""
    context = Context()
    log_path = Path(ref)
    if ref.endswith(".eval") and log_path.is_file():
        from evalogy.report.log_adapter import read_log, sealed_log_counts, void_diagnostics

        if (counts := sealed_log_counts(log_path)) is not None:
            return _sealed_output({"counts": counts}, json_output)

        log = read_log(log_path)
        if sealed_log(log.eval.metadata):
            return _sealed_output({"counts": {"attempts": len(log.samples or [])}}, json_output)
        if diagnostics := void_diagnostics(log):
            if json_output:
                _print_json({"ok": False, "status": "void", "diagnostics": diagnostics, "report": None, "verdict": None})
            else:
                typer.echo("Void run: " + ", ".join(d["signature"] for d in diagnostics))
            raise typer.Exit(code=int(ExitCode.RUNTIME_ERROR))
        report_data = report_to_dict(log)
        if json_output:
            _print_json({
                "ok": True,
                "report": report_data,
                "verdict": verdict_of(report_data),
            })
        else:
            typer.echo(render_markdown(report_data), nl=False)
        return

    record = _record_for_ref(context, ref)
    if record.sealed:
        return _sealed_output(run_result_payload(record), json_output)
    if json_output:
        _print_json(run_result_payload(record))
        return
    markdown = record.markdown()
    if markdown is None and (report_data := record.report()) is not None:
        markdown = render_markdown(report_data, protocol=(record.receipt() or {}).get("protocol"))
    if markdown is None:
        raise SpecError(f"run {record.id} has no report")
    typer.echo(markdown, nl=False)


def _print_table(headers: tuple[str, ...], rows: list[tuple[str, ...]]) -> None:
    # One tuple argument, not `max(a, *bs)`: with zero rows `*bs` unpacks to nothing and
    # `max(a)` treats the lone int as an iterable to exhaust, raising TypeError instead
    # of just returning `a`.
    widths = [
        max((len(headers[index]), *(len(row[index]) for row in rows)))
        for index in range(len(headers))
    ]
    typer.echo("  ".join(cell.ljust(widths[index]) for index, cell in enumerate(headers)))
    for row in rows:
        typer.echo("  ".join(cell.ljust(widths[index]) for index, cell in enumerate(row)))


@app.command()
@_guard
def history(
    archived: bool = typer.Option(False, "--archived"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """List saved and bundled runs."""
    context = Context()
    payloads = [
        run_result_payload(record, include_report=False)
        for record in context.store.list(include_archived=archived)
    ]
    if json_output:
        _print_json({"ok": True, "runs": payloads})
        return
    rows = []
    for payload in payloads:
        if payload.get("sealed"):
            _sealed_output(payload, False)
            continue
        verdict = payload["verdict"]
        when = payload["created_at"][:16]
        if payload["source"] == "bundled":
            when += " (bundled)"
        rows.append((
            payload["id"],
            payload["request"]["model"],
            payload["request"]["suite"],
            str(payload["request"]["k"]),
            verdict["label"] if verdict else payload["status"],
            f"{verdict['pass_k_rate']:.0%}" if verdict else "—",
            when,
        ))
    _print_table(("ID", "MODEL", "SUITE", "K", "VERDICT", "PASS^K", "WHEN"), rows)


@app.command()
@_guard
def archive(
    ref: str = typer.Argument(..., metavar="REF"),
    restore: bool = typer.Option(False, "--restore"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Archive or restore a home run."""
    context = Context()
    record = _record_for_ref(context, ref)
    record = context.store.set_archived(record.id, not restore)
    if record.sealed:
        return _sealed_output(run_result_payload(record), json_output)
    if json_output:
        _print_json(run_result_payload(record, include_report=False))
    else:
        action = "restored" if restore else "archived"
        typer.echo(f"{action} {record.id}")


@app.command("import")
@_guard
def import_log(
    log: str = typer.Argument(..., metavar="LOG"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Import an existing Inspect .eval log into history."""
    context = Context()
    record = context.store.import_log(Path(log))
    payload = run_result_payload(record)
    if record.sealed:
        return _sealed_output(payload, json_output)
    if json_output:
        _print_json(payload)
    else:
        typer.echo(payload["verdict"]["sentence"] if payload["verdict"] else payload["error"])
        typer.echo(f"imported as {record.id}")


def _catalog_human(catalog: dict, section: str | None) -> None:
    selected = [section] if section else ["suites", "models", "scorers", "providers"]
    for index, name in enumerate(selected):
        if index:
            typer.echo("")
        typer.echo(name)
        if name == "suites":
            for row in catalog["suites"]:
                typer.echo(
                    f"{row['name']}  {row['label']}  {row['questions']}  {row['kind']}"
                )
        elif name == "models":
            for row in catalog["models"]:
                state = "connected" if row["connected"] else "not connected"
                typer.echo(f"{row['id']}  {row['provider']}  {state}")
        elif name == "providers":
            for row in catalog["providers"]:
                state = "connected" if row["connected"] else "not connected"
                fields = ",".join(field["id"] for field in row["fields"])
                typer.echo(f"{row['id']}  {row['label']}  {state}  {fields}")
        elif name == "scorers":
            for row in catalog["scorers"]:
                typer.echo(f"{row['engine']}  {row['version']}")
    defaults = catalog["defaults"]
    typer.echo("")
    typer.echo(
        "defaults: "
        f"suite={defaults['suite']}  engine={defaults['engine']}  k={defaults['k']}  "
        f"scaffold={defaults['scaffold']}  seed={defaults['seed']}"
    )


def _show_catalog(section: str | None, json_output: bool, context: Context) -> None:
    payload = catalog_module.build_catalog(env=os.environ, suites_dir=context.suites_dir)
    if json_output:
        # Scoped like the human branch below: a specific section (e.g. "providers" from
        # `catalog providers --json` or the no-provider `connect --json`) must not still
        # hand back the full suites/models/scorers/providers catalog.
        body = {section: payload[section]} if section else {
            key: payload[key] for key in ("suites", "models", "scorers", "providers")
        }
        _print_json({"ok": True, **body, "defaults": payload["defaults"]})
    else:
        _catalog_human(payload, section)


@app.command()
@_guard
def catalog(
    section: CatalogSection | None = typer.Argument(None),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """List suites, models, scorers, and provider connection state."""
    _show_catalog(section.value if section else None, json_output, Context())


def _reject_control_characters(value: str) -> None:
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise SpecError("value must not contain control characters")


def _stdin_secret() -> str:
    return sys.stdin.readline().strip()


@app.command()
@_guard
def connect(
    provider: str | None = typer.Argument(None, metavar="PROVIDER"),
    key_stdin: bool = typer.Option(False, "--key-stdin"),
    base_url: str | None = typer.Option(None, "--base-url"),
    test_model: str | None = typer.Option(None, "--test", metavar="MODEL"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Save a provider connection without putting credentials in argv."""
    context = Context()
    if provider is None:
        _show_catalog("providers", json_output, context)
        return

    provider_spec = PROVIDERS.get(provider)
    if provider_spec is None:
        raise SpecError(f"unknown provider: {provider}")
    if not is_connectable(provider_spec):
        raise SpecError(f"provider '{provider}' does not use stored configuration")
    field_ids = {field.id for field in provider_spec.fields}
    if base_url is not None and "base_url" not in field_ids:
        raise SpecError("provider does not accept: base_url")

    api_key = None
    if FIELD_API_KEY in field_ids:
        api_key = _stdin_secret() if key_stdin else typer.prompt("API key", hide_input=True)
        _reject_control_characters(api_key)

    # providers.connect() only calls paths.ensure_home() (which chmods the home
    # directory 0700) down its `env_file is None` branch; passing an explicit env_file
    # — as every CLI call does — skips it, so on a fresh install `connect` as the first
    # command would otherwise leave ~/.evalogy created at the process umask instead of
    # the 0700 every other code path treats as this directory's invariant.
    paths.ensure_home()
    provider_row = providers.connect(
        provider,
        api_key=api_key,
        base_url=base_url,
        env_file=context.env_file,
        invalidate=lambda: None,
    )
    probe_result = providers.probe(test_model) if test_model else None
    if json_output:
        _print_json({"ok": True, "provider": provider_row, "probe": probe_result})
        return

    typer.echo(f"✓ saved to {context.env_file} (0600)")
    if probe_result is not None:
        if probe_result["ok"]:
            typer.echo(
                f"✓ probe ok: {probe_result['model']} answered in "
                f"{probe_result['latency_seconds']:.1f} s"
            )
        else:
            typer.echo(f"✗ probe failed: {probe_result['error']}")


def _comparison_line(label: str, result: dict) -> str:
    return (
        f"{label}: A wins {result['a_wins']} · B wins {result['b_wins']} · "
        f"both pass {result['both_pass']} · both fail {result['both_fail']} · "
        f"McNemar p={result['p_value']:.3g}"
    )


@app.command()
@_guard
def compare(
    a: str = typer.Argument(..., metavar="A"),
    b: str = typer.Argument(..., metavar="B"),
    intervention: str = typer.Option("model", "--intervention"),
    require_comparable: bool = typer.Option(False, "--require-comparable"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Compare two runs with paired outcomes and compatibility checks."""
    context = Context()
    record_a = _record_for_ref(context, a)
    record_b = _record_for_ref(context, b)
    sealed = record_a.sealed or record_b.sealed
    record_a = context.store.analysis_input(record_a)
    record_b = context.store.analysis_input(record_b)
    for record in (record_a, record_b):
        if record.data["status"] != "completed":
            raise SpecError(f"run {record.id} is {record.data['status']}: both runs must have completed reports")
    report_a = record_a.report()
    report_b = record_b.report()
    if report_a is None or report_b is None:
        raise SpecError("both runs must have completed reports")
    receipt_a, receipt_b = record_a.receipt(), record_b.receipt()
    try:
        result = compare_reports(
            report_a,
            report_b,
            intervention=intervention,
            receipt_a=receipt_a,
            receipt_b=receipt_b,
        )
    except ValueError as exc:
        # compare_reports raises a bare ValueError for a bad --intervention; without this
        # it falls through _guard's catch-all as a RUNTIME_ERROR (exit 4) instead of the
        # SPEC_ERROR (exit 3) this CLI uses everywhere else for bad user input.
        raise SpecError(str(exc)) from None
    if sealed:
        overall = result["overall"]
        counts = {key: overall[key] for key in ("matched", "a_wins", "b_wins", "both_pass", "both_fail", "discordant")}
        _sealed_output({"ok": True, "comparable": result["compatible"], "counts": counts}, json_output)
        if require_comparable and not result["compatible"]:
            raise typer.Exit(code=int(ExitCode.GATE_FAILED))
        return
    payload = {"ok": True, "comparable": result["compatible"], **result}
    if json_output:
        protocols = {"a": (receipt_a or {}).get("protocol"), "b": (receipt_b or {}).get("protocol")}
        if any(protocol and protocol.get("derivation") for protocol in protocols.values()):
            payload["protocols"] = protocols
        _print_json(payload)
    else:
        dimensions = (
            result["changed_dimensions"]
            if result["compatible"]
            else result["unexpected_dimensions"]
        )
        typer.echo(
            f"comparable: {'yes' if result['compatible'] else 'no'} "
            f"({', '.join(dimensions) if dimensions else 'none'})"
        )
        typer.echo(_comparison_line("overall", result["overall"]))
        for category in result["categories"]:
            typer.echo(_comparison_line(category["key"], category))

    if require_comparable and not result["compatible"]:
        detail = ", ".join(result["unexpected_dimensions"])
        _raise_gate_failed(json_output, f"the two runs are not comparable: {detail}")


def _invoke_app(argv: list[str]) -> int | None:
    """Run the canonical command tree in-process for one-release aliases. Under
    standalone_mode=False, Click intercepts the typer.Exit that _guard raises on every
    handled failure and returns its code instead of exiting — so every caller must
    check this return value and re-raise, or a failed delegated command silently
    exits 0."""
    return typer.main.get_command(app).main(
        args=argv,
        prog_name="evalogy",
        standalone_mode=False,
    )


report_alias = typer.Typer(add_completion=False)


@report_alias.command()
def _report_alias(
    log: str = typer.Argument(...),
    out: Path | None = typer.Option(None, "--out", "-o"),
) -> None:
    """Deprecated evalogy-report entry point."""
    click.echo("evalogy-report is deprecated — use: evalogy report …", err=True)
    if out is None:
        result = _invoke_app(["report", log])
    else:
        with out.open("w", encoding="utf-8") as output:
            with redirect_stdout(output):
                result = _invoke_app(["report", log])
    if result:
        raise typer.Exit(code=result)


leaderboard_alias = typer.Typer(
    add_completion=False,
)


@leaderboard_alias.command(
    context_settings={"ignore_unknown_options": True, "allow_extra_args": True},
)
def _leaderboard_alias(context: typer.Context) -> None:
    """Deprecated evalogy-leaderboard entry point."""
    click.echo(
        "evalogy-leaderboard is deprecated — use: evalogy leaderboard …",
        err=True,
    )
    arguments = list(context.args)
    if "--verify" in arguments:
        subcommand = "verify"
        arguments.remove("--verify")
    elif "--extract" in arguments:
        subcommand = "extract"
        arguments.remove("--extract")
    else:
        subcommand = "render"
    result = _invoke_app(["leaderboard", subcommand, *arguments])
    if result:
        raise typer.Exit(code=result)


api_alias = typer.Typer(
    add_completion=False,
)


@api_alias.command(
    context_settings={"ignore_unknown_options": True, "allow_extra_args": True},
)
def _api_alias(context: typer.Context) -> None:
    """Deprecated evalogy-api entry point."""
    click.echo("evalogy-api is deprecated — use: evalogy ui --no-open", err=True)
    result = _invoke_app(["ui", "--no-open", *context.args])
    if result:
        raise typer.Exit(code=result)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
