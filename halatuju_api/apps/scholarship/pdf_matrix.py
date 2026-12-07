"""The 2-D matrix arithmetic the render pre-filter (`pdf_render_check`) charges a page with.

A PDF matrix is the six numbers (a b c d e f) of the content operators cm and Tm. Split out of
`pdf_render_check` on 2026-12-07 (TD-697) to keep that file under the 600-line standard: the same four
functions, moved, with no change.
"""
import math


def _mul(a, b):
    """The matrix product a x b (PDF order: a applied first)."""
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2],
            a[2] * b[1] + a[3] * b[3], a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def _det(m) -> float:
    return m[0] * m[3] - m[1] * m[2]


def _stretch(m) -> float:
    """The most the matrix ``m`` stretches any direction (its largest singular value)."""
    s = m[0] * m[0] + m[1] * m[1] + m[2] * m[2] + m[3] * m[3]
    d = _det(m)
    return math.sqrt((s + math.sqrt(max(s * s - 4 * d * d, 0.0))) / 2)


def _ctm_point(m, x, y):
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]
