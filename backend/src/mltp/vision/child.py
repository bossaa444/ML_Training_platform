"""The image training process: ``python -m mltp.vision.child <spec.json>``.

Same protocol as ``mltp.training.child``: one JSON object per output line for progress, then
``result.json`` or ``error.json`` in the run's folder.
"""

import json
import sys
import traceback
from pathlib import Path

from mltp.training.errors import TrainError
from mltp.training.spec import ERROR_FILE
from mltp.vision.spec import ImageSpec
from mltp.vision.train import run_image_training

EXIT_FAILED = 2


def say(**message: object) -> None:
    print(json.dumps(message, ensure_ascii=False), flush=True)


_last: dict[str, object] = {"fraction": 0.0, "stage": "load"}


def report(fraction: float, stage: str) -> None:
    _last.update(fraction=round(fraction, 4), stage=stage)
    say(fraction=_last["fraction"], stage=stage, log=None)


def log(line: str) -> None:
    # the parent reads progress and log from the same line, so a log line repeats the last progress
    say(fraction=_last["fraction"], stage=_last["stage"], log=line)


def main(argv: list[str]) -> int:
    spec = ImageSpec.model_validate_json(Path(argv[1]).read_text(encoding="utf-8"))
    out = Path(spec.out_dir)
    try:
        run_image_training(spec, report, log)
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
