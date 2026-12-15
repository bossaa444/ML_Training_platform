import pytest

torch = pytest.importorskip("torch")

from hypothesis import given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

from mltp.vision.bundle import ImageBundle  # noqa: E402
from mltp.vision.predict import predict_probabilities, top_k  # noqa: E402


class Identity(torch.nn.Module):
    """A 'model' whose input already is the logits, so the test controls them exactly."""

    def forward(self, x: "torch.Tensor") -> "torch.Tensor":
        return x


def bundle_for(count: int) -> ImageBundle:
    classes = [f"class_{i}" for i in range(count)]
    return ImageBundle("custom_cnn", classes, 64, [0.0] * 3, [1.0] * 3, Identity())


@st.composite
def logits_and_k(draw: st.DrawFn) -> tuple[list[float], int]:
    count = draw(st.integers(min_value=2, max_value=200))
    if draw(st.booleans()):  # all logits equal: every class is equally likely
        row = [draw(st.floats(-50, 50))] * count
    else:
        row = draw(
            st.lists(st.floats(-50, 50), min_size=count, max_size=count),
        )
    k = draw(st.integers(min_value=1, max_value=count + 10))
    return row, k


# Feature: image-classification, Property 5: ผลทำนายเป็นความน่าจะเป็นที่เรียงถูกต้อง
@settings(max_examples=150, deadline=None)
@given(case=logits_and_k())
def test_probabilities_are_valid_and_top_k_is_sorted(case: tuple[list[float], int]) -> None:
    row, k = case
    bundle = bundle_for(len(row))

    probabilities = predict_probabilities(bundle, torch.tensor([row], dtype=torch.float32))[0]
    top = top_k(bundle.classes, probabilities, k)

    assert len(probabilities) == len(row)
    assert all(0.0 <= p <= 1.0 for p in probabilities)
    assert abs(sum(probabilities) - 1.0) <= 1e-6
    assert len(top) == min(k, len(row))
    values = [p for _, p in top]
    assert values == sorted(values, reverse=True)
    assert all(label in bundle.classes for label, _ in top)
    assert len({label for label, _ in top}) == len(top)
    assert values[0] == max(probabilities)


def test_top_k_orders_by_probability_and_keeps_class_order_on_ties() -> None:
    assert top_k(["a", "b", "c"], [0.2, 0.5, 0.3], 2) == [("b", 0.5), ("c", 0.3)]
    assert top_k(["a", "b", "c"], [1 / 3] * 3, 5) == [("a", 1 / 3), ("b", 1 / 3), ("c", 1 / 3)]
