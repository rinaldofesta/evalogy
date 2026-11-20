"""The tessera CLI with OpenAI models served through the Responses API.

The framework picks that API by model name and does not know the gpt-6 names; the chat endpoint refuses
function tools with reasoning for them. Nothing else of the run changes.
"""
import sys
from pathlib import Path

import tessera.runner as runner


def responses_eval(**kwargs):
    import inspect_ai

    from tessera.evals.task import tessera_probes
    from tessera.report.log_adapter import read_log

    logs = inspect_ai.eval(tessera_probes, model_args={"responses_api": True}, **kwargs)
    return read_log(Path(logs[0].location))


runner._default_eval = responses_eval

from tessera.cli import main  # noqa: E402

sys.exit(main())
