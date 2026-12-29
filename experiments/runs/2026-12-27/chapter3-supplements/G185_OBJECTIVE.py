"""G185. Convex upper bound for the probability of missing the first target.
Input matrix rows are prior-centered feature contrasts of the mean positive
against each negative in the first risk group that contains a positive.
Static columns must already have been divided by sqrt(0.05 * M), where
M is the number of training defects. The prior score differences are separate.
Each block is (number of negatives, number of positives), in row order.

Requires NumPy and SciPy. No file access, label lookup or network requests.
"""
import math

import numpy as np
from scipy.linalg import solve


def blocks_for(pairs, n):
    sizes, offset = [], 0
    for negative, positive in pairs:
        if type(negative) is not int or type(positive) is not int or min(negative, positive) < 1:
            raise ValueError('Each block needs both classes')
        sizes.append((slice(offset, offset + negative), positive))
        offset += negative
    if offset != n:
        raise ValueError('Blocks do not partition the feature rows')
    return sizes


def objective(margin, blocks, factors=False):
    """Return the unregularized loss, negative gradient and optional Hessian factors."""
    losses, roots = [], []
    probability = np.zeros_like(margin, dtype=np.float64)
    for section, m in blocks:
        z = -margin[section] - math.log(m)
        peak = max(0., float(z.max()))
        base = math.exp(-peak)
        exp_z = np.exp(z - peak)
        denominator = base + float(exp_z.sum())
        losses.append(peak + math.log(denominator))
        probability[section] = q = exp_z / denominator
        if factors:
            # Hessian block = diag(q)-q q^T = L L^T.
            # The unscheduled category has mass base / denominator.
            root = np.sqrt(q)
            h = np.eye(len(q)) - np.outer(root, root) / (1 + math.sqrt(base / denominator))
            roots.append((section, root[:, None] * h))
    return math.fsum(losses), probability, roots


def iterate(gram, offset, q, roots, alpha):
    """Newton direction in the basis of training contrasts, using block products."""
    n = len(offset)
    shift = gram @ alpha
    rhs = q.copy()
    right = np.empty_like(gram)
    for section, factor in roots:
        rhs[section] += factor @ (factor.T @ shift[section])
        right[:, section] = gram[:, section] @ factor
    matrix = np.empty_like(gram)
    for section, factor in roots:
        matrix[section] = factor.T @ right[section]
    matrix.flat[::n + 1] += 1.
    correction = solve(matrix, right.T @ rhs, assume_a='pos', check_finite=True)
    for section, factor in roots:
        rhs[section] -= factor @ correction[section]
    return rhs - alpha


def fit(x, offset, sizes, check=lambda: None):
    """Compute the convex optimum and return reproducible numerical diagnostics."""
    x = np.asarray(x, dtype=np.float64)
    offset = np.asarray(offset, dtype=np.float64)
    if x.ndim != 2 or offset.shape != (len(x),) or not np.isfinite(x).all() or not np.isfinite(offset).all():
        raise ValueError('Invalid contrast matrix or prior scores')
    blocks = blocks_for(sizes, len(x))
    check()
    gram = x @ x.T
    alpha = np.zeros(len(x), dtype=np.float64)
    for step in range(50):
        check()
        w = x.T @ alpha
        margin = offset + x @ w
        loss, q, roots = objective(margin, blocks, True)
        value = loss + .5 * float(w @ w)
        error = float(np.linalg.norm(w - x.T @ q))
        if not (np.isfinite(w).all() and math.isfinite(error) and math.isfinite(value)):
            raise ArithmeticError('Nonfinite objective')
        if error <= 1.e-10:
            return alpha, w, error, value, step
        direction = iterate(gram, offset, q, roots, alpha)
        diff = gram @ direction
        slope = float((alpha - q) @ diff)
        if not math.isfinite(slope) or slope > 1.e-11:
            raise ArithmeticError('Not a descent direction')
        scale = 1.
        for _ in range(60):
            proposed = alpha + scale * direction
            shifted = margin + scale * diff
            penalty = .5 * float(proposed @ (shifted - offset))
            trial = objective(shifted, blocks)[0] + penalty
            if trial <= value + 1.e-4 * scale * slope + 1.e-12 * max(1., value):
                break
            scale *= .5
        else:
            raise ArithmeticError('Line search failed')
        alpha = proposed
    raise ArithmeticError('Iteration limit')


def self_test():
    """Check analytic losses, gradients, Hessian products and ill-conditioned designs."""
    x = np.array([[1., 0., 2.], [1., 0., 2.], [0., 0., 0.], [-1., 1., 0.]])
    prior = np.array([.25, .25, 0., -1.])
    shapes = [(3, 2), (1, 1)]
    parts = blocks_for(shapes, 4)
    loss, q, roots = objective(prior, parts, True)
    expected = math.log1p((2*math.exp(-.25)+1)/2) + math.log1p(math.e)
    if abs(loss-expected) >= 1.e-13:
        raise AssertionError('Loss')
    for section, lower in roots:
        expected = np.diag(q[section]) - np.outer(q[section], q[section])
        np.testing.assert_allclose(lower @ lower.T, expected, rtol=1.e-12, atol=1.e-14)
    direction = np.array([.25, -1., 0., .75])
    eps = 1.e-5
    a = objective(prior+eps*direction, parts)[0]
    b = objective(prior-eps*direction, parts)[0]
    if abs((a-b)/(2*eps) + q @ direction) > 1.e-8:
        raise AssertionError('Gradient')
    dual, w, error, value, _ = fit(x, prior, shapes)
    np.testing.assert_allclose(w, x.T @ dual, atol=1.e-12)
    if error > 1.e-10 or not 0 < value < loss:
        raise AssertionError('Optimum')
    zero = fit(np.zeros((0, 3)), np.zeros(0), [])
    if np.any(zero[1]) or zero[2:] != (0., 0., 0):
        raise AssertionError('No supervision')
    for bad in ([(1,1)], [(4,0)], [(4,1.5)]):
        try:
            fit(x, prior, bad)
        except ValueError:
            continue
        raise AssertionError('Block validation')
    return True


if __name__ == '__main__':
    if self_test():
        print('Objective checks passed')
