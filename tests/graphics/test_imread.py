"""Image loading compatibility tests for imread."""

from __future__ import annotations

import numpy as np
import pytest

from conftest import run_source


def test_imread_loads_image_path(tmp_path, monkeypatch):
    import matplotlib.pyplot as plt

    monkeypatch.chdir(tmp_path)
    source = np.zeros((12, 16, 3), dtype=np.uint8)
    source[:, :, 0] = 255
    plt.imsave("portrait.png", source)

    ns, _ = run_source("pixels = imread('portrait.png');\\n")
    assert ns["pixels"].shape[:2] == (12, 16)
    assert ns["pixels"].shape[2] in (3, 4)
    assert np.max(ns["pixels"][:, :, 0]) == 1.0


def test_imread_missing_file_has_clear_error():
    from malt.errors import RuntimeError_

    with pytest.raises(RuntimeError_, match="imread: cannot read"):
        run_source("pixels = imread('missing-image-file.png');\\n")
