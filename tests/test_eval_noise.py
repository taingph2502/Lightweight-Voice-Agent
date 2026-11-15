import numpy as np
import pytest

pytest.importorskip("soxr")
from eval.run_noise import mix  # noqa: E402


@pytest.mark.parametrize("snr", [20, 10, 5])
def test_mix_has_requested_snr(snr):
    rng = np.random.default_rng(0)
    speech = rng.normal(0, 0.05, 16000).astype(np.float32)
    noise = rng.normal(0, 0.3, 16000).astype(np.float32)
    added = mix(speech, noise, snr) - speech
    assert np.isclose(10 * np.log10(np.mean(speech**2) / np.mean(added**2)), snr, atol=0.01)


def test_mix_never_clips():
    speech = np.full(1000, 0.9, np.float32)
    assert np.abs(mix(speech, np.ones(1000, np.float32), 5)).max() <= 1
