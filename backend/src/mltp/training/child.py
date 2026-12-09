"""The training process: ``python -m mltp.training.child <spec.json>``.

Training runs in a process of its own so that a run can be stopped for real (scikit-learn cannot
be interrupted from inside), so that a model that runs out of memory takes down only itself, and
so a GPU is given back when the run ends. The parent reads progress from this process's output
(one JSON object per line) and the result from files in the run's folder.
"""

import json
import sys
import traceback
from pathlib import Path

from mltp.training.errors import TrainError
from mltp.training.spec import ERROR_FILE, TrainSpec
from mltp.training.train import check_spec_columns, run_training

EXIT_FAILED = 2


def say(**message: object) -> None:
    print(json.dumps(message, ensure_ascii=False), flush=True)


def report(fraction: float, stage: str, log: str | None) -> None:
    say(fraction=round(fraction, 4), stage=stage, log=log)


def main(argv: list[str]) -> int:
    spec = TrainSpec.model_validate_json(Path(argv[1]).read_text(encoding="utf-8"))
    out = Path(spec.out_dir)
    try:
        check_spec_columns(spec)
        run_training(spec, report)
        return 0
    except TrainError as error:
        failure = {"code": error.code, "params": error.params, "detail": error.detail}
    except MemoryError:
        failure = {"code": "training.out_of_memory", "params": {}, "detail": ""}
    except Exception as error:
        tail = "".join(traceback.format_exception(error)[-3:])[-1500:]
        failure = {
            "code": "training.failed",
            "params": {},
            "detail": f"{type(error).__name__}: {error}\n{tail}"[:2000],
        }
    out.mkdir(parents=True, exist_ok=True)
    (out / ERROR_FILE).write_text(json.dumps(failure, ensure_ascii=False), encoding="utf-8")
    return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main(sys.argv))
