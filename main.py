"""Fastest maze shortest-path solver: hybrid bitboard / bidirectional BFS.

Reads mazes from /input/<id>.in and writes one answer per maze to
/output/<id>.out (falls back to stdin/stdout when /input is absent, for
local testing).  Each maze is a rectangular grid of '#', '.', 'S', 'E';
mazes are separated by one empty line.  The answer is the number of
4-directional moves in a shortest S->E path, or -1 if unreachable.

Two engines, chosen per maze by wall density:

* Bitboard bidirectional BFS (open / random-wall mazes).  The whole grid
  is packed into one Python int, one bit per cell, keeping the newline
  of each row as a permanently-zero separator bit so left/right shifts
  can never wrap into the next row.  One BFS level from either end is
  four shifts, three ORs and one AND against the not-yet-visited mask,
  however wide the frontier is.  Levels alternate between the S side
  and the E side; the first level that touches the other side's visited
  set gives the exact shortest length.

* Flat bidirectional BFS (dense / perfect / corridor mazes, where the
  path winds for thousands of moves and a whole-grid bitboard level
  would be paid per move).  The grid is padded with a wall border in a
  bytearray, distances from both ends share one signed list, and the
  smaller frontier is expanded a level at a time.

A bitboard run whose level count grows far beyond the Manhattan lower
bound (a winding path in a sparse maze) is abandoned and restarted on
the flat engine, so no maze shape can make the bitboard engine blow the
time cap.  Wall-free mazes answer the Manhattan distance directly and
one-row / one-column mazes are answered by a single wall scan.
"""

import os
import sys

# Byte -> '1' for open cells ('.', 'S', 'E'), '0' for walls and newlines.
_BITS = bytes(49 if c in b".SE" else 48 for c in range(256))


def _bitboard(block, stride, s, e, cap):
    """Bidirectional BFS over one big int.  None if the level cap is hit."""
    open_mask = int(block.translate(_BITS), 2)
    top = len(block) - 1
    fa = 1 << (top - s)
    fb = 1 << (top - e)
    va = fa
    vb = fb
    ra = open_mask ^ fa  # open cells the S side has not visited
    rb = open_mask ^ fb  # open cells the E side has not visited
    da = db = 0
    while da + db <= cap:
        na = ((fa << 1) | (fa >> 1) | (fa << stride) | (fa >> stride)) & ra
        da += 1
        if na & vb:
            return da + db
        if not na:
            return -1
        va |= na
        ra ^= na
        fa = na
        nb = ((fb << 1) | (fb >> 1) | (fb << stride) | (fb >> stride)) & rb
        db += 1
        if nb & va:
            return da + db
        if not nb:
            return -1
        vb |= nb
        rb ^= nb
        fb = nb
    return None


def _flat(block, rows_n, cols, s, e):
    """Bidirectional BFS on a wall-padded byte grid, smaller frontier first.

    dist[c] > 0: reached from S in dist[c] - 1 moves.
    dist[c] < 0: reached from E in -dist[c] - 1 moves.  0: unreached.
    """
    width = cols + 2
    grid = bytearray(b"#" * (width * (rows_n + 2)))
    for i, row in enumerate(block.split(b"\n")):
        off = (i + 1) * width + 1
        grid[off:off + cols] = row
    stride = cols + 1
    s = (s // stride + 1) * width + s % stride + 1
    e = (e // stride + 1) * width + e % stride + 1
    dist = [0] * len(grid)
    dist[s] = 1
    dist[e] = -1
    fa = [s]
    fb = [e]
    da = db = 0
    best = 1 << 30
    g = grid
    d = dist
    w = width
    while fa and fb:
        if da + db + 1 >= best:
            break
        if len(fa) <= len(fb):
            da += 1
            nf = []
            ap = nf.append
            nd = da + 1
            for c in fa:
                n = c - 1
                v = d[n]
                if v == 0:
                    if g[n] != 35:
                        d[n] = nd
                        ap(n)
                elif v < 0:
                    cand = da - v - 1
                    if cand < best:
                        best = cand
                n = c + 1
                v = d[n]
                if v == 0:
                    if g[n] != 35:
                        d[n] = nd
                        ap(n)
                elif v < 0:
                    cand = da - v - 1
                    if cand < best:
                        best = cand
                n = c - w
                v = d[n]
                if v == 0:
                    if g[n] != 35:
                        d[n] = nd
                        ap(n)
                elif v < 0:
                    cand = da - v - 1
                    if cand < best:
                        best = cand
                n = c + w
                v = d[n]
                if v == 0:
                    if g[n] != 35:
                        d[n] = nd
                        ap(n)
                elif v < 0:
                    cand = da - v - 1
                    if cand < best:
                        best = cand
            fa = nf
        else:
            db += 1
            nf = []
            ap = nf.append
            nd = -db - 1
            for c in fb:
                n = c - 1
                v = d[n]
                if v == 0:
                    if g[n] != 35:
                        d[n] = nd
                        ap(n)
                elif v > 0:
                    cand = db + v - 1
                    if cand < best:
                        best = cand
                n = c + 1
                v = d[n]
                if v == 0:
                    if g[n] != 35:
                        d[n] = nd
                        ap(n)
                elif v > 0:
                    cand = db + v - 1
                    if cand < best:
                        best = cand
                n = c - w
                v = d[n]
                if v == 0:
                    if g[n] != 35:
                        d[n] = nd
                        ap(n)
                elif v > 0:
                    cand = db + v - 1
                    if cand < best:
                        best = cand
                n = c + w
                v = d[n]
                if v == 0:
                    if g[n] != 35:
                        d[n] = nd
                        ap(n)
                elif v > 0:
                    cand = db + v - 1
                    if cand < best:
                        best = cand
            fb = nf
    return best if best < (1 << 30) else -1


def solve_maze(block):
    nl = block.find(b"\n")
    cols = nl if nl >= 0 else len(block)
    stride = cols + 1
    rows_n = (len(block) + 1) // stride
    s = block.find(b"S")
    e = block.find(b"E")
    if s == e:
        return 0
    if rows_n == 1 or cols == 1:
        lo, hi = (s, e) if s < e else (e, s)
        if b"#" in block[lo:hi]:
            return -1
        return (hi - lo) // stride if cols == 1 else hi - lo
    sr, sc = divmod(s, stride)
    er, ec = divmod(e, stride)
    manhattan = abs(sr - er) + abs(sc - ec)
    if manhattan == 1:
        return 1
    walls = block.count(35)
    if walls == 0:
        return manhattan
    cells = rows_n * cols
    if cells > 4096 and walls * 100 >= cells * 36:
        return _flat(block, rows_n, cols, s, e)
    # Bitboard cost grows with levels x cells while the flat engine pays
    # per visited cell, so past roughly 1500 levels on a large grid the
    # flat engine wins even on a sparse maze (measured break-even).
    if cells > 20000 and manhattan > 1500:
        return _flat(block, rows_n, cols, s, e)
    # Sparse maze: bitboard levels are cheap, but a path that winds far
    # beyond the Manhattan bound belongs on the flat engine instead.
    cap = 2 * manhattan + 600
    if cells > 4096 and cap > 1500:
        cap = 1500
    ans = _bitboard(block, stride, s, e, cap)
    if ans is None:
        return _flat(block, rows_n, cols, s, e)
    return ans


def solve(data):
    if b"\r" in data:
        data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    data = data.strip(b"\n")
    if not data:
        return b""
    return ("\n".join(str(solve_maze(b)) for b in data.split(b"\n\n")) + "\n").encode()


def main():
    try:
        names = os.listdir("/input")
    except OSError:
        names = []
    if names:
        name = names[0]
        with open("/input/" + name, "rb") as fh:
            out = solve(fh.read())
        os.makedirs("/output", exist_ok=True)
        stem = name[:-3] if name.endswith(".in") else name
        with open("/output/" + stem + ".out", "wb") as fh:
            fh.write(out)
    else:
        sys.stdout.buffer.write(solve(sys.stdin.buffer.read()))


if __name__ == "__main__":
    main()
