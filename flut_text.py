"""Text on the wall, only the letters. Example: python3 flut_text.py "Hello" --move bounce,rotate"""
import argparse, gc, os, random, re, sys, time
from functools import cache, lru_cache
from itertools import accumulate
from math import ceil, cos, floor, hypot, inf, radians, sin
from operator import length_hint
from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFont
import flut_common
from flut_common import CANVAS, TEXT, run

# text
SIZE = 70               # height of the letters in pixels, 'max' = as big as fits
POS = None               # middle of the text, for example 960, 540; None = middle of the canvas

# colors, short = fast: b'7B5', b'80', b'F'
#COLORS = [b'75B54B', b'13AEA3', b'999FCD', b'B78FBF', b'EB5D9D', b'EB6F83', b'F28931', b'FAB93E']
COLORS = [b'F00']
COLOR_SECONDS = 1        # until the next color, 0 = no change
FADE = True             # True = smooth change, COLOR_SECONDS for each
SPREAD = 'letters'          # 'text' = one color for all, 'letters' = every letter its own, 'flow' = smoothly through the text
SHARE = 1                # part of the letters' pixels, evenly spread: .3 = 30 %, each painted more often; 1 = all
BACKGROUND = None        # None = only the letters

# outline, in the color of the letters
OUTLINE = 0              # pixels, 0 = none, at most a twentieth of SIZE: wider ones run into each other
FILL = None              # color inside, does not change; None = hollow

# movement
BOUNCE = 60              # pixels per second
SCROLL = 240             # pixels per second; a text wider than the canvas runs like a snake, line after line
NEXT_LINE = 'up'         # where the snake goes at the edge, 'up' or 'down'
ROTATE = 12              # degrees per second, -12 = the other way
DEMO = 'still', 'rotate', 'scroll', 'bounce', 'bounce,rotate', 'snake'     # after scroll a bounce: it brings the text back
DEMO_SECONDS = 20        # for each of them
FPS = 60                 # new pictures per second, fewer = less CPU
QUIET_SECONDS = 0        # a text that stands still looks for a quieter place every so often, for example 60; 0 = never. It takes 18 s, colors wait
QUIET_POINTS = 10        # it goes there if so many % more of it would be visible, two times in a row

# network
LINKS = {'': 8}          # adapter: connections, 8 at most; two: {'eth0': 8, 'eth1': 4}; '' = the system chooses
MAX_MBIT = 0             # all connections together, 0 = no limit

FONT = os.path.dirname(__file__) + '/jersey-10-latin-400-normal.ttf'
SQUARES = ImageFont.truetype(FONT, 56 / 3)     # one pixel per square of the font: a letter is 10 high, a line 15
W, H = CANVAS
rgb = lambda color: ImageColor.getrgb('#' + (color * 3 if len(color) < 3 else color).decode())
WHEEL = []               # every color and 15 steps from there to the next one, these in 3 digits
for color, after in zip(COLORS, COLORS[1:] + COLORS[:1]):
    a, b = rgb(color), rgb(after)
    WHEEL += [b'%X%X%X' % tuple(round((p * (16 - n) + q * n) / 16 / 17) for p, q in zip(a, b)) if n and a != b else color for n in range(16)]

@cache
def cell(char):
    # left, top, right, bottom, width; in squares
    return *SQUARES.getbbox(char), int(SQUARES.getlength(char))

def wrap(scale):
    # the lines of the text: breaks between words, only where one gets too long
    lines = []
    for line in args.text.split('\n'):
        new, *words = line.split(' ')
        for word in words:
            longer = new + ' ' + word
            if (SQUARES.getlength(longer) - 1) * scale > W - 2 * OUTLINE or len(longer) > args.line:
                lines.append(new)
                longer = word
            new = longer
        lines.append(new)
    return lines

def layout(lines, scale):
    # every letter with its middle, seen from the middle of the text; width, height
    found, w = [], 0
    for n, line in enumerate(lines):
        x = 0
        for char in line:
            left, top, right, bottom, wide = cell(char)
            if top < bottom:                 # not a space
                found.append((char, x + (left + right) / 2, 15 * n + top, 15 * n + bottom))
            x += wide
        w = max(w, x - 1)
    top, bottom = min(f[2] for f in found), max(f[3] for f in found)
    return tuple((char, (x - w / 2) * scale, (a + b - top - bottom) / 2 * scale) for char, x, a, b in found), w * scale, (bottom - top) * scale

def crawl(way):
    # the snake, like layout(): line 0 runs to the left, line 1 to the right ..., after the last one again line 0
    letters = []
    for char, a, b in snake:
        n, a = divmod((way - a) % (LINES * W), W)
        letters.append((char, (W / 2 - a) * (-1) ** n, b + (n - (LINES - 1) / 2) * scale * {'up': -15, 'down': 15}[NEXT_LINE]))
    return tuple(letters), W, LINES * 15 * scale

@cache
def glyph(char):
    # picture of a letter: 255 letter or outline, 254 inside, so it is its own mask
    left, top, right, bottom = [scale * v for v in cell(char)[:4]]
    img = Image.new('L', (right - left + 2 * OUTLINE, bottom - top + 2 * OUTLINE))
    inside = 2 if FILL else 0
    ImageDraw.Draw(img).text((OUTLINE - left, OUTLINE - top), char, inside if OUTLINE else 1, font, stroke_width=OUTLINE, stroke_fill=1)
    return img.point([0, 255, 254] + [0] * 253)

def runs(img, value):
    # where value is in every column: from, to; 'v' and then 'v*' is found four times as fast as 'v+'
    w, h = img.size
    data = img.transpose(Image.TRANSPOSE).tobytes()
    return [[m.span() for m in re.finditer(value + value + b'*', data[i * h:i * h + h])] for i in range(w)]

def holes(w, h):
    # 255 = send this pixel: any share evenly spread, without clumps
    row = bytes(255 * (x * 193 % 256 < SHARE * 256) for x in range(256)) * (w // 256 + 2)
    return Image.frombytes('L', (w, h), b''.join(row[18 * y % 256:][:w] for y in range(h)))

@lru_cache(100)
def turned(char, angle):
    img = thin = glyph(char).rotate(angle, expand=True)
    if SHARE < 1:
        thin = ImageChops.darker(img, holes(*img.size))
    return img, runs(thin, b'\xff'), runs(thin, b'\xfe') if FILL else []

@cache
def rows(color):
    return [b'%d %s\n' % (y, color) for y in range(H)]

@cache
def starts(n):
    # where each row starts in a column, n = length of a command without its y; below the canvas: the end; above it, -1, -2 ...: 0
    ends = [*accumulate(n + len(str(y)) for y in range(H))]
    return [0] + ends + ends[-1:] * 9999 + [0] * 9999

@cache
def column(x, color):
    # all commands of one column of the canvas; memoryview: a slice is no copy
    head = b'PX %d ' % x
    return memoryview(head + head.join(rows(color))), starts(len(head) + len(color) + 2)

@lru_cache(1)
def draw(shape, x, y, angle, hue):
    # the commands of a picture in parts of about 128 kB; x, y = its middle, hue = place in WHEEL; the last one is kept
    letters, w, h = shape
    c, s = cos(radians(angle)), sin(radians(angle))
    out = []
    def place(a, b):                         # in the text -> on the canvas
        return x + a * c + b * s, y - a * s + b * c
    def add(left, top, cols, color):         # runs in columns -> commands
        ready = color in (FILL, BACKGROUND) or SPREAD != 'flow' and not FADE    # few colors: columns with the color in them, else with #
        for i, col in enumerate(cols, left):
            if col and 0 <= i < W:
                data, start = column(i, color if ready else b'#')
                found = [data[start[top + a]:start[top + b]] for a, b in col]
                out.extend(found if ready else [b''.join(found).replace(b'#', color)])
    if BACKGROUND:                           # a box, one square wider than the text
        a, b = w / 2 + edge, h / 2 + edge
        box = Image.new('L', CANVAS)
        ImageDraw.Draw(box).polygon([place(-a, -b), place(a, -b), place(a, b), place(-a, b)], 255)
    band = max(8, scale // 2) if SPREAD == 'flow' else W         # columns with the same color
    for k, (char, a, b) in enumerate(letters):
        img, cols, inside = turned(char, angle)
        a, b = place(a, b)
        left, top = floor(a - img.width / 2 + .5), floor(b - img.height / 2 + .5)       # round() would part the letters
        if -img.width < left < W and -img.height < top < H:
            for n in range(0, img.width, band):
                place_in_text = {'text': 0, 'letters': 16 * k, 'flow': (left + n - x + w // 2) // band}[SPREAD]
                add(left + n, top, cols[n:n + band], WHEEL[(hue + place_in_text) % len(WHEEL)])
            add(left, top, inside, FILL)
            if BACKGROUND:                   # without the letter
                box.paste(0, (left, top), img)
    if BACKGROUND:
        area = box.getbbox() or (0, 0, 0, 0)
        add(*area[:2], runs(box.crop(area), b'\xff'), BACKGROUND)
    n = ceil(11 * sum(len(piece) for piece in out[::11]) / (1 << 17)) or any(out)    # every 11th is enough to know the size, unless all of them are empty
    parts = [b''.join(out[i::n]) for i in range(n)]      # each goes over the whole picture: all of it stays visible alike
    while out:                               # in steps: all at once would stop every connection for a moment
        del out[-9999:]
    return parts

def bounce(at, way, side, room):
    # back at both ends, with a random jump of up to 10 pixels; wider than the canvas: from end to end
    low, high = sorted((side / 2, room - side / 2))
    if -20 - 3 * edge < room - side < 20:    # no room, or only outline and box are too wide
        return room / 2, way
    if at <= low:
        return low + random.randint(0, 10), 1
    if at >= high:
        return high - random.randint(0, 10), -1
    return at, way

parts, new = [], iter([])                    # the picture, and its parts that nobody has taken yet

def part(i):
    while not (ring := parts):               # nothing on the canvas
        time.sleep(.01)
    return next(new, None) or (old := ring[i % len(ring)]) * (int(min(125 * MAX_MBIT or inf, 1 << 14)) // (len(old) + 1) or 1)      # every part once, then all again, a tiny one many times: less CPU

def look(places):
    # how much of the text is visible, in %: at the first place, its own, and at others: 100 of its pixels are painted there as often as the text
    global parts, new
    lines = [random.choice(part.splitlines()) for part in random.choices(parts, map(len, parts), k=100)]     # all at once would stop the connections for a moment
    spots = [[b'PX %d %d %02X%02X%02X\n' % ((int(p) + round(a) - round(x)) % W, (int(q) + round(b) - round(y)) % H, *rgb(color))
              for _, p, q, color in map(bytes.split, lines)] for a, b in places]
    parts = [b''.join({*part.splitlines(True), *sum(spots[1:], [])[n::len(parts)]}) for n, part in enumerate(parts)]     # mixed with the text: painted at the same times
    ask = [b''.join(line[:-8] + b'\n' for line in [*{*sum(spots, [])}][n::4]) for n in range(4)]       # small questions, else answers get lost
    flut_common.answers = []
    for question in [b''] * 3 + ask * 10 + [b''] * 3:        # 1 s until the pixels are on the wall, 1 s for the last answers
        new = iter([*new, question])
        time.sleep(random.uniform(.2, .6))   # 16 s of questions: in a shorter time equal places look different
    return [sum(map(b''.join(flut_common.answers).upper().count, spot)) / 10 for spot in spots]        # each is asked ten times

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, epilog='All else: variables at the top of the file.')
    parser.add_argument('text', nargs='?', default=TEXT)
    parser.add_argument('--move', default='', help='bounce, scroll, rotate or several: bounce,rotate')
    parser.add_argument('--pos', metavar='X,Y', default=POS or (W / 2, H / 2), type=lambda s: [int(v) for v in s.split(',')],
                        help='middle of the text at the start')
    parser.add_argument('--line', metavar='N', default=inf, type=int, help='at most N letters in a line')
    parser.add_argument('--demo', action='store_true', help='all movements in turn')
    args = parser.parse_args()
    flut_common.INTERFACES = [name for name, n in LINKS.items() for _ in range(n)]
    flut_common.MAX_MBIT = MAX_MBIT
    moves = DEMO if args.demo else [args.move]
    _, w, h = layout(wrap(0), 1)             # for 'max': the size in squares, without automatic line breaks
    if 'rotate' in str(moves):               # fits at every angle
        w = h = hypot(w, h)
    scale = max(1, int(min((W - 2 * OUTLINE) / w, (H - 2 * OUTLINE) / h))) if SIZE == 'max' else round(SIZE / 10)
    block = layout(wrap(scale), scale)
    font = ImageFont.truetype(FONT, scale * 56 / 3)
    edge = OUTLINE + scale if BACKGROUND else OUTLINE            # around the text: outline and box
    snake, w, _ = layout([args.text.replace('\n', ' ')], scale)
    LINES = max(2, ceil(w / W + .1))         # of the snake
    if '\n' not in args.text and w > W - 2 * OUTLINE:
        moves = [move.replace('scroll', 'snake') for move in moves]
    x, y = args.pos
    dx, dy, angle, turn, way = 1, 1, 0, 0, W - x
    better = []                              # quieter places, seen once
    run(part)
    gc.disable()                             # would only search through all the pieces
    sys.setswitchinterval(.0001)             # a connection never waits long for the drawing
    begin = now = time.monotonic()
    while any(moves) or COLOR_SECONDS or QUIET_SECONDS or not parts:
        then, now = now, max(now + 1 / FPS, time.monotonic())        # late: a bigger step
        seconds = now - then
        move = moves[int((now - begin) / DEMO_SECONDS) % len(moves)]
        if 'rotate' in move or turn:         # goes on until it stands upright
            angle += ROTATE * seconds
        turn = int(angle / 3) * 3 % 360      # in steps of 3 degrees
        shape = block
        if 'snake' in move:
            way += SCROLL * seconds
            shape, x = crawl(round(way)), W / 2
        c, s = abs(cos(radians(turn))), abs(sin(radians(turn)))
        a, b = shape[1] + 2 * edge, shape[2] + 2 * edge              # with outline and box
        w, h = a * c + b * s, a * s + b * c
        if 'scroll' in move:
            x -= SCROLL * seconds
            if x < -w / 2:
                x += W + w
        elif 'bounce' in move and 'snake' not in move:
            x, dx = bounce(x + dx * BOUNCE * seconds, dx, w, W)
        if 'bounce' in move:
            y, dy = bounce(y + dy * BOUNCE * seconds, dy, h, H)
        change = (now - begin) / COLOR_SECONDS if COLOR_SECONDS else 0
        picture = draw(shape, round(x), round(y), turn, int(change * 16) if FADE else int(change) * 16)
        while length_hint(new) or time.monotonic() < now:            # every picture is sent completely
            time.sleep(.005)
        parts, new = picture, iter(picture)
        if QUIET_SECONDS and parts and not any(moves) and (now - begin) % QUIET_SECONDS < seconds and w <= W and h <= H:
            again, places = better, [(random.uniform(w / 2, W - w / 2), random.uniform(h / 2, H - h / 2)) for _ in range(99)]
            if places := again or [(a, b) for a, b in places if abs(a - x) > w or abs(b - y) > h][:6]:       # not on the text itself
                here, *there = look([(x, y)] + places)
                print(f'{here:.0f} % visible here, elsewhere', *map(round, there))
                better = [place for v, place in sorted(zip(there, places)) if v > here + QUIET_POINTS]
                if again and better:
                    (x, y), better = better[-1], []
