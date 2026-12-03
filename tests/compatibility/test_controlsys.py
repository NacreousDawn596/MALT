"""Control systems toolbox (tf, step, dcgain, stepinfo, interconnections)."""

from __future__ import annotations

import numpy as np
import pytest
from conftest import run_source

from malt.runtime.controlsys import (
    dcgain,
    feedback,
    parallel,
    pole,
    series,
    ss,
    stepinfo,
    tf,
    zero,
)


def test_tf_dcgain_first_order():
    sys = tf(2, [1, 3])
    assert dcgain(sys).reshape(-1)[0] == pytest.approx(2 / 3)


def test_tf_dcgain_integrator_is_inf():
    sys = tf(1, [1, 0])
    assert np.isinf(dcgain(sys).reshape(-1)[0])


def test_step_response_returns_output():
    ns, _ = run_source("sys = tf(1, [1 1]);\ny = step(sys);\n")
    y = np.asarray(ns["y"]).reshape(-1)
    assert y.size > 1
    assert y[-1] == pytest.approx(1.0, rel=1e-3)  # DC gain of 1/(s+1) is 1


def test_stepinfo_struct_fields():
    sys = tf(1, [1, 1])  # first-order: no overshoot
    info = stepinfo(sys)
    assert "Overshoot" in info._fields
    assert "SettlingTime" in info._fields
    assert info._fields["Overshoot"] == pytest.approx(0.0, abs=1e-6)


def test_series_multiplies():
    g = series(tf(1, [1, 1]), tf(1, [1, 2]))
    assert np.allclose(g.den, np.polymul([1, 1], [1, 2]))
    assert np.allclose(g.num, [1])


def test_parallel_adds():
    g = parallel(tf(1, [1, 1]), tf(1, [1, 1]))
    assert np.allclose(g.num, [2, 2])
    assert np.allclose(g.den, [1, 2, 1])


def test_feedback_negative():
    # 1/s with unity feedback -> 1/(s+1)
    cl = feedback(tf(1, [1, 0]), tf(1))
    assert np.allclose(cl.num, [1])
    assert np.allclose(cl.den, [1, 1])


def test_pole_and_zero():
    sys = tf([1, 1], [1, 3, 2])  # zero at -1, poles at -2, -1
    assert np.allclose(np.sort(pole(sys).reshape(-1)), [-2, -1])
    assert np.allclose(zero(sys).reshape(-1), [-1])



def test_zero_transfer_function_is_valid_but_zero_denominator_is_not():
    from malt.runtime.controlsys import RuntimeError_, tf

    system = tf([0, 0], [1, 2, 1])
    assert np.allclose(system.num, [0])
    with pytest.raises(RuntimeError_):
        tf([1], [0, 0])


def test_matlab_multi_output_tf2ss_and_bode():
    ns, _ = run_source(
        " [A, B, C, D] = tf2ss(2, [1 3]);\n"
        " sys = tf(1, [1 1]);\n"
        " [mag, phase, w] = bode(sys);\n"
    )
    assert np.allclose(ns["A"], [[-3]])
    assert np.allclose(ns["B"], [[1]])
    assert np.allclose(ns["C"], [[2]])
    assert np.allclose(ns["D"], [[0]])
    assert np.asarray(ns["mag"]).ndim == 2
    assert np.asarray(ns["phase"]).shape == np.asarray(ns["mag"]).shape
    assert np.asarray(ns["w"]).shape == np.asarray(ns["mag"]).shape
    assert np.all(np.asarray(ns["mag"]) >= 0)


def test_step_returns_time_for_two_outputs():
    ns, _ = run_source(
        "sys = tf(1, [1 1]);\n"
        "[y, t] = step(sys);\n"
    )
    y = np.asarray(ns["y"]).reshape(-1)
    t = np.asarray(ns["t"]).reshape(-1)
    assert y.size > 1
    assert y.size == t.size
    assert t[0] == pytest.approx(0.0)
    assert y[-1] == pytest.approx(1.0, rel=1e-3)


def test_stepinfo_uses_actual_steady_state_change():
    info = stepinfo(tf(5, [1, 1]))
    assert info._fields["SteadyState"] == pytest.approx(5.0, rel=1e-3)
    assert info._fields["RiseTime"] == pytest.approx(2.197, rel=0.02)
    assert info._fields["Overshoot"] == pytest.approx(0.0, abs=1e-6)


def test_feedback_accepts_default_unity_sensor():
    closed_loop = feedback(tf(1, [1, 0]))
    assert np.allclose(closed_loop.num, [1])
    assert np.allclose(closed_loop.den, [1, 1])


def test_state_space_poles_and_append_keep_state_space_model():
    from malt.runtime.controlsys import StateSpace, append, pole

    first = tf(1, [1, 1])
    second = tf(2, [1, 2])
    combined = append(first, second)
    assert isinstance(combined, StateSpace)
    assert combined.A.shape == (2, 2)
    assert combined.B.shape == (2, 2)
    assert combined.C.shape == (2, 2)
    assert combined.D.shape == (2, 2)
    assert np.allclose(np.sort(pole(ss([[-2]], [[1]], [[3]], [[0]])).reshape(-1)), [-2])


def test_controllability_observability_lqr_and_acker():
    from malt.runtime.controlsys import acker, ctrb, lqr, obsv

    A = np.array([[0.0, 1.0], [-2.0, -3.0]])
    B = np.array([[0.0], [1.0]])
    C = np.array([[1.0, 0.0]])
    assert np.allclose(ctrb(A, B), [[0, 1], [1, -3]])
    assert np.allclose(obsv(A, C), [[1, 0], [0, 1]])
    gain = acker(A, B, [-4, -5])
    assert np.allclose(np.sort_complex(np.linalg.eigvals(A - B @ gain)), [-5, -4])
    lqr_gain = lqr(A, B, np.eye(2), np.array([[1.0]]))
    assert lqr_gain.shape == (1, 2)


def test_lyap_uses_matlab_sign_convention():
    from malt.runtime.controlsys import lyap

    A = np.array([[-2.0]])
    Q = np.array([[8.0]])
    X = lyap(A, Q)
    assert np.allclose(A @ X + X @ A.T + Q, 0.0)


def test_minreal_preserves_transfer_gain():
    from malt.runtime.controlsys import minreal

    reduced = minreal(tf([2, 2], [3, 3]))
    assert np.allclose(reduced.num, [2])
    assert np.allclose(reduced.den, [3])
