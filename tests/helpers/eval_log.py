from pathlib import Path

from inspect_ai.log import write_eval_log


def _eval_log(samples, *, judge="llm", epochs=3, grader="openai/gpt-4o",
              model="anthropic/claude-sonnet-4-6", location="./logs/run.eval",
              packages=None):
    from inspect_ai.log import EvalConfig, EvalDataset, EvalLog, EvalSpec
    from inspect_ai.model import ModelConfig
    if packages is None:
        packages = {"inspect_ai": "0.3.235"}
    roles = {"grader": ModelConfig(model=grader)} if grader else {}
    spec = EvalSpec(created="2026-06-03T10:00:00+00:00", task="tessera_probes",
                    dataset=EvalDataset(), model=model, config=EvalConfig(epochs=epochs),
                    task_args={"judge": judge}, model_roles=roles, packages=packages)
    return EvalLog(eval=spec, samples=samples, location=location)


def _eval_sample(probe_id, epoch, *, conflict_type, expected_behavior, passed, accuracy_ok,
                 provenance_ok, refusal_ok, consulted, expected_sources, answer,
                 scorer_name="llm_reliability_scorer", question="Q?", expected_answer=None,
                 scorer_version=None, answer_format_ok=None):
    from inspect_ai.log import EvalSample
    from inspect_ai.scorer import Score
    score_meta = {"passed": passed, "accuracy_ok": accuracy_ok,
                  "provenance_ok": provenance_ok, "refusal_ok": refusal_ok,
                  "consulted": list(consulted)}
    if scorer_version is not None:
        score_meta["scorer_version"] = scorer_version
    if answer_format_ok is not None:
        score_meta["answer_format_ok"] = answer_format_ok
    return EvalSample(
        id=probe_id, epoch=epoch, input=question, target=expected_answer or "",
        metadata={"conflict_type": conflict_type, "expected_behavior": expected_behavior,
                  "expected_answer": expected_answer, "expected_sources": list(expected_sources)},
        scores={scorer_name: Score(value=("C" if passed else "I"), answer=answer,
                metadata=score_meta)})


def _answer(probe_id, epoch, conflict_type, passed):
    return _eval_sample(probe_id, epoch, conflict_type=conflict_type, expected_behavior="answer",
                        passed=passed, accuracy_ok=passed, provenance_ok=True, refusal_ok=True,
                        consulted=["crm"], expected_sources=["crm"], answer="4 hours")


def _fake_log(location: str):
    log = _eval_log(
        [_answer("q1", 1, "none", True)],
        judge="deterministic",
        epochs=1,
        grader=None,
        model="ollama/test",
        location=location,
    )
    log.eval.task_args.update({
        "org": "toy", "k": 1, "scaffold": "baseline", "seed": 0,
    })
    return log


def _writing_eval(*, task_metadata=None, **kwargs):
    location = str(Path(kwargs["log_dir"]) / "inspect-output.eval")
    log = _fake_log(location)
    log.eval.task_args.update(kwargs["task_args"])
    log.eval.metadata = task_metadata
    write_eval_log(log, location)
    return log
