"""Job types the system can run. Later tasks register ingest, profile, train and predict here."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

from mltp.connectors.job import FetchParams, run_fetch
from mltp.datasets.ingest import IngestParams, run_ingest
from mltp.datasets.prepare_job import ApplyParams, run_apply
from mltp.datasets.profile_job import ProfileParams, run_profile
from mltp.jobs.context import JobContext, JobFailure
from mltp.serving.job import PredictParams, run_predict
from mltp.training.train_job import TrainParams, run_train
from mltp.vision.ingest import IngestImagesParams, run_ingest_images
from mltp.vision.predict_job import PredictImagesParams, run_predict_images
from mltp.vision.train_job import ImageTrainParams, run_train_image


@dataclass(frozen=True)
class JobType:
    name: str
    params_model: type[BaseModel]
    run: Callable[[JobContext, Any], dict[str, Any] | None]


class SleepParams(BaseModel):
    seconds: float = Field(default=5.0, ge=0, le=600)
    steps: int = Field(default=10, ge=1, le=100)
    fail_at_step: int | None = Field(default=None, ge=1)


def run_sleep(ctx: JobContext, params: SleepParams) -> dict[str, Any]:
    """A harmless job that only waits. It proves the queue, progress, cancel and recovery."""
    per_step = params.seconds / params.steps
    ctx.log(f"started: {params.steps} steps")
    for step in range(1, params.steps + 1):
        ctx.sleep(per_step)
        if params.fail_at_step == step:
            raise JobFailure("job.sample_failure", f"failure requested at step {step}")
        ctx.progress(step / params.steps, f"{step}/{params.steps}")
        ctx.log(f"step {step} done")
    return {"steps": params.steps}


REGISTRY: dict[str, JobType] = {
    "sleep": JobType("sleep", SleepParams, run_sleep),
    "ingest_csv": JobType("ingest_csv", IngestParams, run_ingest),
    "profile_dataset": JobType("profile_dataset", ProfileParams, run_profile),
    "apply_recipe": JobType("apply_recipe", ApplyParams, run_apply),
    "train_model": JobType("train_model", TrainParams, run_train),
    "batch_predict": JobType("batch_predict", PredictParams, run_predict),
    "fetch_connector": JobType("fetch_connector", FetchParams, run_fetch),
    "ingest_images": JobType("ingest_images", IngestImagesParams, run_ingest_images),
    "train_image": JobType("train_image", ImageTrainParams, run_train_image),
    "batch_predict_images": JobType(
        "batch_predict_images", PredictImagesParams, run_predict_images
    ),
}
