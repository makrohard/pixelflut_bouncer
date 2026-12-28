"""Copies a random piece of the canvas to another place, then the next one: python3 flut_copy.py"""
import random, re, socket, threading, time
from flut_common import CANVAS, SERVER, THREADS, send

SIZE = 400, 300  # of the piece
SECONDS = 5      # how long a copy stays
BORDER = 4       # white frame, 0 = none
ASK = 2000       # pixels per question, the server loses answers if it is too many

def read(xs, ys):
    row = [b'PX %b ' % x for x in xs] + [b'']
    answers, missing = bytearray(), 0
    with socket.create_connection(SERVER, 10) as sock:
        sock.settimeout(.5)
        for i, y in enumerate(ys, 1):        # always up to ASK questions open
            sock.sendall((y + b'\n').join(row))
            missing += len(xs)
            try:
                while missing > (ASK - len(xs) if i < len(ys) else 0) and (data := sock.recv(65536)):
                    answers += data
                    missing -= data.count(b'\n')
            except TimeoutError:             # lost pixels stay out
                missing = 0
    if not answers:
        raise OSError('no answer')
    return re.findall(rb'PX (\d+) (\d+) ([0-9a-fA-F]{6})\n', answers)

def copy():
    w, h = SIZE
    while True:
        (x0, y0), (x1, y1) = [(random.randint(0, CANVAS[0] - w), random.randint(0, CANVAS[1] - h)) for _ in '12']
        if abs(x0 - x1) >= w or abs(y0 - y1) >= h:       # no overlap
            break
    xs = {b'%d' % (x0 + x): b'PX %d ' % (x1 + x) for x in range(BORDER, w - BORDER)}
    ys = {b'%d' % (y0 + y): b'%d ' % (y1 + y) for y in range(BORDER, h - BORDER)}
    # short colors: FFFFFF = F, AABBCC = ABC; the server garbles a few answers
    lines = [xs[x] + ys[y] + (c[:1] if len(set(c)) < 2 else c[::2] if c[::2] == c[1::2] else c) + b'\n'
             for x, y, c in read(xs, ys) if x in xs and y in ys]
    print(f'{x0},{y0} -> {x1},{y1}: {len(lines) * 100 // (len(xs) * len(ys))} % read')
    random.shuffle(lines)
    edges = *range(BORDER), *range(w - BORDER, w)
    lines[:0] = [b'PX %d %d F\n' % (x1 + x, y1 + y) for y in range(h)
                 for x in (edges if BORDER <= y < h - BORDER else range(w))]     # frame first
    return [b''.join(lines[i::THREADS]) for i in range(THREADS)]

if __name__ == '__main__':
    frames = [copy()]
    for nr in range(THREADS):
        threading.Thread(target=send, args=(nr, lambda i: frames[0][i % THREADS]), daemon=True).start()
    try:
        while True:
            start = time.time()
            try:
                following = copy()       # read while the last copy is still shown
            except OSError as e:
                print(f'reading: {e}, keeping the last copy')
                following = frames[0]
            time.sleep(max(0, start + SECONDS - time.time()))
            frames[0] = following        # send() takes it from here
    except KeyboardInterrupt:
        pass
