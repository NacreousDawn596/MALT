"""Control systems: transfer-function and state-space models and analysis."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy import signal as _sig

from ..errors import RuntimeError_
from . import graphics as _graphics
from .arrays import as_array, scalar_value
from .cells import Struct


def _poly(x: Any) -> np.ndarray:
    a = as_array(x)
    if isinstance(a, str):
        raise RuntimeError_("transfer function coefficients must be numeric")
    a = np.asarray(a, dtype=float).reshape(-1)
    if a.size == 0:
        raise RuntimeError_("transfer function coefficients cannot be empty")
    if not np.all(np.isfinite(a)):
        raise RuntimeError_("transfer function coefficients must be finite")
    # A zero numerator is valid; normalize any all-zero vector to [0].
    return np.trim_zeros(a, trim="f") if np.any(a) else np.array([0.0])


class TransferFunction:
    """A continuous-time SISO transfer function ``num(s) / den(s)``."""

    __slots__ = ("num", "den")

    def __init__(self, num: Any, den: Any) -> None:
        self.num = _poly(num)
        self.den = _poly(den)
        if self.den.size == 0 or not np.any(self.den):
            raise RuntimeError_("transfer function denominator cannot be zero")

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"tf(num={np.array2string(self.num, precision=6)}, "
            f"den={np.array2string(self.den, precision=6)})"
        )

    def _scipy(self) -> _sig.TransferFunction:
        return _sig.TransferFunction(self.num, self.den)


class StateSpace:
    """A continuous-time state-space model ``dx = A x + B u; y = C x + D u``."""

    __slots__ = ("A", "B", "C", "D")

    def __init__(self, A: Any, B: Any, C: Any, D: Any) -> None:
        self.A = np.atleast_2d(np.asarray(as_array(A), dtype=float))
        self.B = np.atleast_2d(np.asarray(as_array(B), dtype=float))
        self.C = np.atleast_2d(np.asarray(as_array(C), dtype=float))
        self.D = np.atleast_2d(np.asarray(as_array(D), dtype=float))
        n = self.A.shape[0]
        if self.A.shape != (n, n):
            raise RuntimeError_("state matrix A must be square")
        if self.B.shape[0] != n or self.C.shape[1] != n:
            raise RuntimeError_("state-space dimensions of A, B, and C are inconsistent")
        if self.D.shape != (self.C.shape[0], self.B.shape[1]):
            raise RuntimeError_("feedthrough matrix D has incompatible dimensions")
        if not all(np.all(np.isfinite(x)) for x in (self.A, self.B, self.C, self.D)):
            raise RuntimeError_("state-space matrices must contain finite values")

    def _scipy(self) -> _sig.StateSpace:
        return _sig.StateSpace(self.A, self.B, self.C, self.D)


def _lti(sys: Any) -> _sig.lti:
    if isinstance(sys, (TransferFunction, StateSpace)):
        return sys._scipy()
    if isinstance(sys, _sig.lti):
        return sys
    raise RuntimeError_("expected a transfer function or state-space model")


def tf(num: Any, den: Any = None) -> TransferFunction:
    if isinstance(num, TransferFunction):
        if den is not None:
            raise RuntimeError_("tf(sys) does not accept a denominator")
        return num
    if den is None:
        den = [1.0]
    return TransferFunction(num, den)


def ss(A: Any, B: Any, C: Any, D: Any) -> StateSpace:
    return StateSpace(A, B, C, D)


def _dcgain_tf(num: np.ndarray, den: np.ndarray) -> float:
    if den[-1] == 0.0:
        return np.inf  # a pure integrator has infinite DC gain
    return float(num[-1] / den[-1])


def dcgain(sys: Any) -> np.ndarray:
    s = _lti(sys)
    if isinstance(s, _sig.StateSpace):
        A = np.asarray(s.A)
        B = np.asarray(s.B)
        C = np.asarray(s.C)
        D = np.asarray(s.D)
        try:
            gain = D - C @ np.linalg.solve(A, B)
        except np.linalg.LinAlgError:
            gain = np.full_like(D, np.nan, dtype=float)
        return np.asarray(gain, dtype=float)
    return np.array([[_dcgain_tf(np.asarray(s.num).reshape(-1), np.asarray(s.den).reshape(-1))]])


def _time_vector(value: Any, name: str) -> np.ndarray:
    t = np.asarray(as_array(value), dtype=float).reshape(-1)
    if t.size < 2:
        raise RuntimeError_(f"{name} must contain at least two samples")
    if not np.all(np.isfinite(t)) or np.any(np.diff(t) <= 0):
        raise RuntimeError_(f"{name} must be finite and strictly increasing")
    return t


def _response(sys: Any, method: str, time_spec: Any = None) -> tuple[np.ndarray, np.ndarray]:
    s = _lti(sys)
    if method not in {"step", "impulse"}:
        raise RuntimeError_(f"unsupported response type: {method}")
    if time_spec is None:
        T, y = _sig.step(s) if method == "step" else _sig.impulse(s)
    else:
        T = _time_vector(time_spec, "time vector")
        T, y = _sig.step(s, T=T) if method == "step" else _sig.impulse(s, T=T)
    return np.asarray(T).reshape(-1), np.asarray(y).reshape(-1)


def _state_step_response(sys: Any, T: np.ndarray) -> np.ndarray:
    s = _lti(sys)
    if isinstance(s, _sig.TransferFunction):
        s = s.to_ss()
    _, _, states = _sig.lsim(s, U=np.ones_like(T), T=T)
    return np.asarray(states)


def _state_impulse_response(sys: Any, T: np.ndarray) -> np.ndarray:
    from scipy.linalg import expm

    s = _lti(sys)
    if isinstance(s, _sig.TransferFunction):
        s = s.to_ss()
    if s.B.shape[1] != 1:
        raise RuntimeError_("impulse state output currently requires a SISO system")
    return np.asarray([expm(s.A * time) @ s.B[:, 0] for time in T])


def step(sys: Any, time_spec: Any = None, nout: int = 1) -> Any:
    """Plot the unit-step response; optionally return time and state vectors."""
    T, y = _response(sys, "step", time_spec)
    _graphics.plot(T, y)
    _graphics.xlabel("Time (seconds)")
    _graphics.ylabel("Amplitude")
    _graphics.title("Step Response")
    outputs = [y.reshape(-1, 1), T.reshape(-1, 1)]
    if nout >= 3:
        outputs.append(_state_step_response(sys, T))
    return outputs[0] if nout <= 1 else tuple(outputs[:nout])


def impulse(sys: Any, time_spec: Any = None, nout: int = 1) -> Any:
    """Plot the unit-impulse response; optionally return time and state vectors."""
    T, y = _response(sys, "impulse", time_spec)
    _graphics.plot(T, y)
    _graphics.xlabel("Time (seconds)")
    _graphics.ylabel("Amplitude")
    _graphics.title("Impulse Response")
    outputs = [y.reshape(-1, 1), T.reshape(-1, 1)]
    if nout >= 3:
        outputs.append(_state_impulse_response(sys, T))
    return outputs[0] if nout <= 1 else tuple(outputs[:nout])


def lsim(sys: Any, u: Any, t: Any, nout: int = 1) -> Any:
    """Plot a simulated response; optionally return time and state trajectories."""
    s = _lti(sys)
    u_arr = np.asarray(as_array(u), dtype=float).reshape(-1)
    t_arr = _time_vector(t, "time vector")
    if u_arr.size != t_arr.size:
        raise RuntimeError_("input signal and time vector must have the same number of samples")
    if not np.all(np.isfinite(u_arr)):
        raise RuntimeError_("input signal must contain finite values")
    T, y, x = _sig.lsim(s, U=u_arr, T=t_arr)
    _graphics.plot(T, y)
    outputs = (np.asarray(y).reshape(-1, 1), np.asarray(T).reshape(-1, 1), np.asarray(x))
    return outputs[0] if nout <= 1 else outputs[:nout]


def _first_cross(t: np.ndarray, y: np.ndarray, level: float) -> float | None:
    """First time (via linear interpolation) the signal crosses ``level``."""
    for i in range(len(t) - 1):
        if (y[i] - level) * (y[i + 1] - level) <= 0:
            if y[i + 1] == y[i]:
                return float(t[i])
            frac = (level - y[i]) / (y[i + 1] - y[i])
            return float(t[i] + frac * (t[i + 1] - t[i]))
    return None


def _settling_time(t: np.ndarray, y: np.ndarray, band: float) -> float:
    """First time after which the normalized response stays within the band."""
    outside = np.abs(y - 1.0) > band
    idx = np.flatnonzero(outside)
    if idx.size == 0:
        return float(t[0])
    if idx[-1] == len(t) - 1:
        return float("inf")
    return float(t[int(idx[-1]) + 1])


def stepinfo(sys: Any, time_spec: Any = None, settling_threshold: Any = 0.02) -> Struct:
    """Return rise time, settling time, overshoot, peak and steady-state value.

    Rise time is measured from 10% to 90% of the actual steady-state change.
    The settling threshold is a fraction of that change (0.02 = 2%).
    """
    T, y = _response(sys, "step", time_spec)
    threshold = float(scalar_value(settling_threshold))
    if not 0.0 < threshold < 1.0:
        raise RuntimeError_("settling threshold must be between 0 and 1")
    yf = float(y[-1])
    y0 = float(y[0])
    delta = yf - y0
    peak_idx = int(np.argmax(y))
    peak = float(y[peak_idx])
    if abs(delta) < 1e-15:
        rise = settling = np.nan
        overshoot = 0.0
    else:
        yn = (y - y0) / delta
        t10 = _first_cross(T, yn, 0.1)
        t90 = _first_cross(T, yn, 0.9)
        rise = (t90 - t10) if (t10 is not None and t90 is not None) else np.nan
        normalized_error = np.abs((y - yf) / delta)
        outside = np.flatnonzero(normalized_error > threshold)
        if outside.size == 0:
            settling = float(T[0])
        elif outside[-1] == len(T) - 1:
            settling = float("inf")
        else:
            settling = float(T[int(outside[-1]) + 1])
        overshoot = max(0.0, (float(np.max((y - yf) / delta))) * 100.0)
    return Struct(
        {
            "RiseTime": float(rise),
            "SettlingTime": float(settling),
            "Overshoot": float(overshoot),
            "Peak": peak,
            "PeakTime": float(T[peak_idx]),
            "SteadyState": yf,
        }
    )


def _as_tf(sys: Any) -> _sig.TransferFunction:
    s = _lti(sys)
    if isinstance(s, _sig.StateSpace):
        s = s.to_tf()
    if not isinstance(s, _sig.TransferFunction):
        raise RuntimeError_("expected a transfer function")
    return s


def _tf_arrays(sys: Any) -> tuple[np.ndarray, np.ndarray]:
    s = _as_tf(sys)
    return np.asarray(s.num).reshape(-1), np.asarray(s.den).reshape(-1)


def feedback(sys1: Any, sys2: Any = 1.0, sign: Any = -1) -> TransferFunction:
    """Feedback interconnection; sign=-1 is negative feedback by default."""
    n1, d1 = _tf_arrays(sys1)
    if not isinstance(sys2, (TransferFunction, StateSpace, _sig.lti)):
        value = np.asarray(as_array(sys2))
        if value.size == 1:
            sys2 = tf(float(value.reshape(-1)[0]))
    n2, d2 = _tf_arrays(sys2)
    sign_value = float(scalar_value(sign))
    if sign_value not in (-1.0, 1.0):
        raise RuntimeError_("feedback sign must be -1 (negative) or +1 (positive)")
    num = np.polymul(n1, d2)
    den = np.polyadd(np.polymul(d1, d2), -sign_value * np.polymul(n1, n2))
    return TransferFunction(num, den)


def series(sys1: Any, sys2: Any) -> TransferFunction:
    """Series interconnection ``sys1 * sys2``."""
    n1, d1 = _tf_arrays(sys1)
    n2, d2 = _tf_arrays(sys2)
    return TransferFunction(np.polymul(n1, n2), np.polymul(d1, d2))


def parallel(sys1: Any, sys2: Any) -> TransferFunction:
    """Parallel interconnection ``sys1 + sys2``."""
    n1, d1 = _tf_arrays(sys1)
    n2, d2 = _tf_arrays(sys2)
    num = np.polyadd(np.polymul(n1, d2), np.polymul(n2, d1))
    den = np.polymul(d1, d2)
    return TransferFunction(num, den)


def pole(sys: Any) -> np.ndarray:
    """Poles of a transfer function or state-space model."""
    s = _lti(sys)
    values = np.linalg.eigvals(s.A) if isinstance(s, _sig.StateSpace) else np.roots(s.den)
    return np.asarray(values).reshape(-1, 1)


def zero(sys: Any) -> np.ndarray:
    """Zeros of a transfer function or state-space model."""
    s = _lti(sys)
    if isinstance(s, _sig.StateSpace):
        z, _, _ = _sig.ss2zpk(s.A, s.B, s.C, s.D)
    else:
        z, _, _ = _sig.tf2zpk(s.num, s.den)
    return np.asarray(z).reshape(-1, 1)


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------


def damp(sys: Any, nout: int = 1) -> Any:
    """Return natural frequency and damping ratio for each pole."""
    p = pole(sys).reshape(-1)
    wn = np.abs(p)
    zeta = np.divide(-np.real(p), wn, out=np.zeros_like(wn, dtype=float), where=wn != 0)
    if nout >= 3:
        return wn.reshape(-1, 1), zeta.reshape(-1, 1), p.reshape(-1, 1)
    if nout == 2:
        return wn.reshape(-1, 1), zeta.reshape(-1, 1)
    return np.column_stack((wn, zeta))


def evalfr(sys: Any, s: Any) -> np.ndarray:
    x = complex(np.asarray(as_array(s)).reshape(-1)[0])
    s_ = _lti(sys)
    num = np.asarray(s_.num).reshape(-1)
    den = np.asarray(s_.den).reshape(-1)
    val = np.polyval(num, x) / np.polyval(den, x)
    return np.array([[complex(val)]])


def isstable(sys: Any) -> np.ndarray:
    """Return 1 when all continuous-time poles are in the open left half-plane."""
    p = pole(sys).reshape(-1)
    return np.array([[1.0 if np.all(np.real(p) < 0) else 0.0]])


def isproper(sys: Any) -> np.ndarray:
    if isinstance(sys, TransferFunction):
        proper = sys.num.size <= sys.den.size
        return np.array([[1.0 if proper else 0.0]])
    return np.array([[1.0]])


def bandwidth(sys: Any) -> np.ndarray:
    s = _lti(sys)
    w, mag, _ = _sig.bode(s)
    mag = np.asarray(mag)
    w = np.asarray(w)
    dc = mag[0]
    target = dc - 3.0
    idx = np.flatnonzero(mag <= target)
    if idx.size == 0:
        return np.array([[float(w[-1])]])
    return np.array([[float(w[idx[0]])]])


def dcgain2(sys: Any) -> np.ndarray:
    return dcgain(sys)


def tfdata(sys: Any, nout: int = 2) -> Any:
    num, den = _tf_arrays(sys)
    outputs = (num.reshape(1, -1), den.reshape(1, -1))
    return outputs[:nout] if nout >= 2 else outputs[0]


def ssdata(sys: Any, nout: int = 4) -> Any:
    s = _lti(sys)
    if isinstance(s, _sig.TransferFunction):
        s = s.to_ss()
    outputs = (np.asarray(s.A), np.asarray(s.B), np.asarray(s.C), np.asarray(s.D))
    return outputs[:nout] if nout >= 2 else outputs[0]


def tf2ss(num: Any, den: Any, nout: int = 4) -> Any:
    outputs = _sig.tf2ss(np.asarray(as_array(num)).flatten(), np.asarray(as_array(den)).flatten())
    return outputs[:nout] if nout >= 2 else outputs[0]


def ss2tf(A: Any, B: Any, C: Any, D: Any, nout: int = 2) -> Any:
    num, den = _sig.ss2tf(np.asarray(as_array(A)), np.asarray(as_array(B)), np.asarray(as_array(C)), np.asarray(as_array(D)))
    outputs = (num.reshape(1, -1), den.reshape(1, -1))
    return outputs[:nout] if nout >= 2 else outputs[0]


def tf2zp(num: Any, den: Any, nout: int = 3) -> Any:
    z, p, k = _sig.tf2zpk(np.asarray(as_array(num)).flatten(), np.asarray(as_array(den)).flatten())
    outputs = (z.reshape(-1, 1), p.reshape(-1, 1), np.array([[k]]))
    return outputs[:nout] if nout >= 2 else outputs[0]


def zp2tf(z: Any, p: Any, k: Any, nout: int = 2) -> Any:
    num, den = _sig.zpk2tf(np.asarray(as_array(z)).flatten(), np.asarray(as_array(p)).flatten(), float(scalar_value(k)))
    outputs = (num.reshape(1, -1), den.reshape(1, -1))
    return outputs[:nout] if nout >= 2 else outputs[0]


def ss2zp(A: Any, B: Any, C: Any, D: Any, nout: int = 3) -> Any:
    z, p, k = _sig.ss2zpk(np.asarray(as_array(A)), np.asarray(as_array(B)), np.asarray(as_array(C)), np.asarray(as_array(D)))
    outputs = (z.reshape(-1, 1), p.reshape(-1, 1), np.array([[k]]))
    return outputs[:nout] if nout >= 2 else outputs[0]


def minreal(sys: Any, tolerance: Any = 1e-9) -> TransferFunction:
    """Cancel matching pole-zero pairs without changing the transfer gain."""
    num, den = _tf_arrays(sys)
    tol = float(scalar_value(tolerance))
    if not np.isfinite(tol) or tol <= 0:
        raise RuntimeError_("minreal tolerance must be a positive finite number")
    numerator_gain, denominator_gain = float(num[0]), float(den[0])
    zeros = list(np.roots(num))
    poles = list(np.roots(den))
    remaining_zeros = list(zeros)
    remaining_poles = list(poles)
    for pole_value in poles:
        if not remaining_zeros:
            break
        distances = np.abs(np.asarray(remaining_zeros) - pole_value)
        match = int(np.argmin(distances))
        scale = max(1.0, abs(pole_value))
        if distances[match] <= tol * scale:
            remaining_zeros.pop(match)
            remaining_poles.remove(pole_value)
    reduced_num = numerator_gain * np.poly(remaining_zeros)
    reduced_den = denominator_gain * np.poly(remaining_poles)
    return TransferFunction(np.real_if_close(reduced_num), np.real_if_close(reduced_den))


def append(*systems: Any) -> StateSpace:
    """Append systems as a block-diagonal state-space model."""
    if not systems:
        raise RuntimeError_("append requires at least one system")
    from scipy.linalg import block_diag

    As, Bs, Cs, Ds = [], [], [], []
    for system in systems:
        item = _lti(system)
        if isinstance(item, _sig.TransferFunction):
            item = item.to_ss()
        As.append(np.asarray(item.A))
        Bs.append(np.asarray(item.B))
        Cs.append(np.asarray(item.C))
        Ds.append(np.asarray(item.D))
    return StateSpace(block_diag(*As), block_diag(*Bs), block_diag(*Cs), block_diag(*Ds))


# ---------------------------------------------------------------------------
# Conversions and discretization
# ---------------------------------------------------------------------------


def c2d(sys: Any, Ts: Any, method: Any = "zoh") -> TransferFunction:
    num, den = _tf_arrays(sys)
    sample_time = float(scalar_value(Ts))
    if not np.isfinite(sample_time) or sample_time <= 0:
        raise RuntimeError_("sample time must be a positive finite number")
    method_map = {
        "zoh": "zoh", "foh": "foh", "tustin": "bilinear",
        "bilinear": "bilinear", "impulse": "impulse",
    }
    key = str(method).lower()
    if key not in method_map:
        raise RuntimeError_(f"unsupported discretization method '{method}'")
    num_d, den_d, _ = _sig.cont2discrete((num, den), sample_time, method=method_map[key])
    return TransferFunction(np.asarray(num_d).flatten(), np.asarray(den_d).flatten())


def _bilinear_subst(poly: np.ndarray, Ts: float) -> np.ndarray:
    """Substitute ``z = (2 + s*Ts) / (2 - s*Ts)`` into a polynomial in ``z``."""
    n = len(poly) - 1
    result = np.zeros(n + 1)
    for k, coef in enumerate(poly):
        a = np.poly1d([Ts, 2.0]) ** k
        b = np.poly1d([-Ts, 2.0]) ** (n - k)
        result = np.polyadd(result, coef * np.polymul(a, b))
    return result


def d2c(sys: Any, Ts: Any = 1.0) -> TransferFunction:
    """Discrete-to-continuous via the inverse bilinear (Tustin) transform."""
    num, den = _tf_arrays(sys)
    sample_time = float(scalar_value(Ts))
    if not np.isfinite(sample_time) or sample_time <= 0:
        raise RuntimeError_("sample time must be a positive finite number")
    return TransferFunction(_bilinear_subst(num, sample_time), _bilinear_subst(den, sample_time))


def pid(Kp: Any, Ki: Any = 0, Kd: Any = 0) -> TransferFunction:
    Kp = float(scalar_value(Kp))
    Ki = float(scalar_value(Ki))
    Kd = float(scalar_value(Kd))
    return TransferFunction([Kd, Kp, Ki], [1.0, 0.0])


# ---------------------------------------------------------------------------
# State-space analysis and design
# ---------------------------------------------------------------------------


def ctrb(A: Any, B: Any) -> np.ndarray:
    """Build the controllability matrix [B AB ... A^(n-1)B]."""
    A = np.asarray(as_array(A), dtype=float)
    B = np.asarray(as_array(B), dtype=float)
    if A.ndim != 2 or A.shape[0] != A.shape[1] or B.ndim != 2 or B.shape[0] != A.shape[0]:
        raise RuntimeError_("ctrb expects square A and compatible B")
    return np.hstack([np.linalg.matrix_power(A, k) @ B for k in range(A.shape[0])])


def obsv(A: Any, C: Any) -> np.ndarray:
    """Build the observability matrix [C; CA; ...; CA^(n-1)]."""
    A = np.asarray(as_array(A), dtype=float)
    C = np.asarray(as_array(C), dtype=float)
    if A.ndim != 2 or A.shape[0] != A.shape[1] or C.ndim != 2 or C.shape[1] != A.shape[0]:
        raise RuntimeError_("obsv expects square A and compatible C")
    return np.vstack([C @ np.linalg.matrix_power(A, k) for k in range(A.shape[0])])


def lqr(A: Any, B: Any, Q: Any, R: Any) -> np.ndarray:
    """Continuous-time LQR gain using the algebraic Riccati equation."""
    from scipy.linalg import solve, solve_continuous_are

    A = np.asarray(as_array(A), dtype=float)
    B = np.asarray(as_array(B), dtype=float)
    Q = np.asarray(as_array(Q), dtype=float)
    R = np.asarray(as_array(R), dtype=float)
    P = solve_continuous_are(A, B, Q, R)
    return solve(R, B.T @ P)


def dlqr(A: Any, B: Any, Q: Any, R: Any) -> np.ndarray:
    from scipy.linalg import solve, solve_discrete_are

    A = np.asarray(as_array(A))
    B = np.asarray(as_array(B))
    Q = np.asarray(as_array(Q))
    R = np.asarray(as_array(R))
    P = solve_discrete_are(A, B, Q, R)
    K = solve(R + B.T @ P @ B, B.T @ P @ A)
    return K


def place(A: Any, B: Any, p: Any) -> np.ndarray:
    from scipy.signal import place_poles

    res = place_poles(np.asarray(as_array(A)), np.asarray(as_array(B)), np.asarray(as_array(p)).flatten())
    return res.gain_matrix


def acker(A: Any, B: Any, p: Any) -> np.ndarray:
    """Compute a SISO state-feedback gain with Ackermann's formula."""
    A = np.asarray(as_array(A), dtype=float)
    B = np.asarray(as_array(B), dtype=float)
    poles = np.asarray(as_array(p), dtype=complex).reshape(-1)
    if A.ndim != 2 or A.shape[0] != A.shape[1] or B.shape != (A.shape[0], 1):
        raise RuntimeError_("acker requires square A and a single input column B")
    n = A.shape[0]
    if poles.size != n:
        raise RuntimeError_("acker requires exactly one desired pole per state")
    controllability = ctrb(A, B)
    if np.linalg.matrix_rank(controllability) < n:
        raise RuntimeError_("acker requires a controllable system")
    coefficients = np.poly(poles)
    phi = np.linalg.matrix_power(A, n)
    for index, coefficient in enumerate(coefficients[1:]):
        phi = phi + coefficient * np.linalg.matrix_power(A, n - index - 1)
    e_n = np.zeros((n, 1))
    e_n[-1, 0] = 1.0
    gain = np.linalg.solve(controllability.T, e_n).T @ phi
    return np.real_if_close(gain)


def lyap(A: Any, Q: Any) -> np.ndarray:
    """Solve A X + X A' + Q = 0 (MATLAB lyap convention)."""
    from scipy.linalg import solve_continuous_lyapunov

    return solve_continuous_lyapunov(
        np.asarray(as_array(A)), -np.asarray(as_array(Q))
    )


def care(A: Any, B: Any, Q: Any, R: Any) -> np.ndarray:
    from scipy.linalg import solve_continuous_are

    return solve_continuous_are(np.asarray(as_array(A)), np.asarray(as_array(B)), np.asarray(as_array(Q)), np.asarray(as_array(R)))


def dare(A: Any, B: Any, Q: Any, R: Any) -> np.ndarray:
    from scipy.linalg import solve_discrete_are

    return solve_discrete_are(np.asarray(as_array(A)), np.asarray(as_array(B)), np.asarray(as_array(Q)), np.asarray(as_array(R)))


# ---------------------------------------------------------------------------
# Frequency response
# ---------------------------------------------------------------------------


def bode(sys: Any, w: Any = None, nout: int = 2) -> Any:
    """Return Bode magnitude (linear), phase (degrees), and optional frequencies."""
    s = _lti(sys)
    if w is None:
        frequencies, magnitude_db, phase = _sig.bode(s)
    else:
        frequencies = np.asarray(as_array(w), dtype=float).flatten()
        if frequencies.size == 0 or np.any(frequencies < 0) or not np.all(np.isfinite(frequencies)):
            raise RuntimeError_("frequency vector must contain finite non-negative values")
        frequencies, magnitude_db, phase = _sig.bode(s, w=frequencies)
    magnitude = 10.0 ** (np.asarray(magnitude_db) / 20.0)
    outputs = (
        magnitude.reshape(-1, 1),
        np.asarray(phase).reshape(-1, 1),
        np.asarray(frequencies).reshape(-1, 1),
    )
    return outputs[:nout] if nout >= 2 else outputs[0]


def freqresp(sys: Any, w: Any) -> np.ndarray:
    """Evaluate the complex frequency response at angular frequencies w."""
    s = _lti(sys)
    w = np.asarray(as_array(w), dtype=float).flatten()
    if w.size == 0 or np.any(w < 0) or not np.all(np.isfinite(w)):
        raise RuntimeError_("frequency vector must contain finite non-negative values")
    _, h = _sig.freqresp(s, w)
    return np.asarray(h).reshape(-1, 1)


def margin(sys: Any, nout: int = 4) -> Any:
    s = _lti(sys)
    w, mag, phase = _sig.bode(s)
    w = np.asarray(w)
    mag = np.asarray(mag)
    phase = np.asarray(phase)
    gm = np.inf
    pm = np.inf
    wcg = np.nan
    wcp = np.nan
    positive_w = np.maximum(w, np.finfo(float).tiny)
    log_w = np.log(positive_w)
    for i in range(len(w) - 1):
        if (phase[i] + 180.0) * (phase[i + 1] + 180.0) <= 0 and phase[i + 1] != phase[i]:
            fraction = (-180.0 - phase[i]) / (phase[i + 1] - phase[i])
            crossing_log_w = log_w[i] + fraction * (log_w[i + 1] - log_w[i])
            wcg = float(np.exp(crossing_log_w))
            magnitude_at_crossing = float(np.interp(crossing_log_w, log_w, mag))
            gm = float(10.0 ** (-magnitude_at_crossing / 20.0))
            break
    for i in range(len(w) - 1):
        if mag[i] * mag[i + 1] <= 0 and mag[i + 1] != mag[i]:
            fraction = -mag[i] / (mag[i + 1] - mag[i])
            crossing_log_w = log_w[i] + fraction * (log_w[i + 1] - log_w[i])
            wcp = float(np.exp(crossing_log_w))
            phase_at_crossing = float(np.interp(crossing_log_w, log_w, phase))
            pm = float(180.0 + phase_at_crossing)
            break
    outputs = (np.array([[gm]]), np.array([[pm]]), np.array([[wcg]]), np.array([[wcp]]))
    return outputs[:nout] if nout >= 2 else outputs[0]


def nyquist(sys: Any, w: Any = None, nout: int = 2) -> Any:
    s = _lti(sys)
    if w is None:
        frequencies, h = _sig.freqresp(s)
    else:
        frequencies = np.asarray(as_array(w), dtype=float).flatten()
        if frequencies.size == 0 or np.any(frequencies < 0) or not np.all(np.isfinite(frequencies)):
            raise RuntimeError_("frequency vector must contain finite non-negative values")
        frequencies, h = _sig.freqresp(s, frequencies)
    outputs = (
        np.asarray(h.real).reshape(-1, 1),
        np.asarray(h.imag).reshape(-1, 1),
        np.asarray(frequencies).reshape(-1, 1),
    )
    return outputs[:nout] if nout >= 2 else outputs[0]


def gensig(kind: Any, tau: Any, tfinal: Any, Ts: Any = None, nout: int = 2) -> Any:
    """Generate sine, square, or pulse test signals and their time vector."""
    kind_name = str(kind).lower()
    final_time = float(scalar_value(tfinal))
    sample_time = float(scalar_value(Ts)) if Ts is not None else final_time / 1000.0
    period = float(scalar_value(tau))
    if not np.isfinite(final_time) or final_time <= 0:
        raise RuntimeError_("final time must be a positive finite number")
    if not np.isfinite(sample_time) or sample_time <= 0:
        raise RuntimeError_("sample time must be a positive finite number")
    if not np.isfinite(period) or period <= 0:
        raise RuntimeError_("signal period must be a positive finite number")
    t = np.arange(0, final_time + sample_time * 0.5, sample_time)
    if kind_name in ("sin", "sine"):
        u = np.sin(2 * np.pi * t / period)
    elif kind_name in ("square", "pulse"):
        u = _sig.square(2 * np.pi * t / period, duty=0.5)
    else:
        raise RuntimeError_(f"unsupported signal type '{kind}'")
    outputs = (u.reshape(-1, 1), t.reshape(-1, 1))
    return outputs[:nout] if nout >= 2 else outputs[0]


def initial(sys: Any, x0: Any, nout: int = 1) -> Any:
    """Return the zero-input response; optionally return time and states."""
    s = _lti(sys)
    if isinstance(s, _sig.TransferFunction):
        s = s.to_ss()
    x0_arr = np.asarray(as_array(x0), dtype=float).reshape(-1)
    if x0_arr.size != s.A.shape[0]:
        raise RuntimeError_("initial state vector must match the number of states")
    t = np.linspace(0.0, 1.0, 100)
    T, y, x = _sig.lsim(s, U=np.zeros_like(t), T=t, X0=x0_arr)
    outputs = (np.asarray(y).reshape(-1, 1), np.asarray(T).reshape(-1, 1), np.asarray(x))
    return outputs[:nout] if nout >= 2 else outputs[0]
