"""Bouncing radar rings: python3 flut_rings.py"""
import time
from functools import cache, lru_cache
from math import ceil
from flut_common import CANVAS, COLORS, FPS, run

RADIUS = 500
GAP = 20         # from ring to ring, an even number
STEP = 5         # growth of the rings per frame
FRAMES = 15 * GAP * (len(COLORS) - 1) // STEP    # long way that ends where it starts
X = [b'PX %d ' % x for x in range(CANVAS[0])]
Y = [[b'%d %s\n' % (y, color) for y in range(CANVAS[1])] for color in COLORS]

@cache
def widths(r):
    # half the width of a circle, from its middle row on
    return [ceil((r * r - y * y) ** .5) for y in range(r)]

@lru_cache
def ring(frame, nr):
    # nr counts from the outside, every second one is the black gap between two rings
    x, y = (round((size - 2 * RADIUS) * abs((n * frame / FRAMES + 1) % 2 - 1)) + RADIUS for n, size in zip((4, 6), CANVAS))
    nr = (RADIUS - 1 - frame * STEP) // (GAP // 2) - nr
    inner, outer = (min(RADIUS, max(0, frame * STEP + n * (GAP // 2))) for n in (nr, nr + 1))
    ends = Y[0 if nr % 2 else 1 + nr // 2 % (len(COLORS) - 1)]
    out = []
    for up, down, a, b in zip(ends[y::-1], ends[y:], widths(inner) + [0] * (outer - inner), widths(outer)):
        xs = X[x - b + 1:x - a + 1] + X[x + a:x + b] + [b'']     # left and right piece, the same in both rows
        out += up.join(xs), down.join(xs)
    return b''.join(out)

if __name__ == '__main__':
    run(lambda i: ring(int(time.time() * FPS) % FRAMES, i % (2 * RADIUS // GAP + 1)))
