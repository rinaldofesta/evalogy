"""The tessera CLI as the panel runs it: six samples at a time, a failed sample tried again, and OpenAI's
gpt-6 models through the Responses API.

At the framework's default of 25 concurrent samples the first batch of requests to the gpt-6 models timed out
before any answer, and the local server answered so slowly that its samples ran into the 600-second limit.
The framework picks the Responses API by model name and does not know the gpt-6 names; the chat endpoint
refuses function tools with reasoning for them. Nothing of the protocol changes.
"""
import sys
from pathlib import Path

import tessera.runner as runner


def panel_eval(**kwargs):
    import inspect_ai

    from tessera.evals.task import tessera_probes
    from tessera.report.log_adapter import read_log

    model_args = {"responses_api": True} if str(kwargs.get("model", "")).startswith("openai/gpt-6") else {}
    logs = inspect_ai.eval(
        tessera_probes, model_args=model_args, max_samples=6, max_connections=6, retry_on_error=3, **kwargs
    )
    return read_log(Path(logs[0].location))


runner._default_eval = panel_eval

from tessera.cli import main  # noqa: E402

sys.exit(main())
