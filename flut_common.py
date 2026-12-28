"""Fast pixelflut patterns, stop with Ctrl+C.
   python3 flut_text.py "Hello"         only the letters, still or moving, see --help; own settings at its top
   python3 flut_rings.py                bouncing rings
Without a text, TEXT below is used. This file: settings and sending for both."""
import select, signal, socket, sys, threading, time
from itertools import count

SERVER = 'your.pixelflut.server', 1234
CANVAS = 1920, 1080      # if the server does not tell its size
TEXT = '40c3'
INTERFACES = [''] * 4    # one per connection, '' = the system chooses; ['eth0'] * 8 + ['eth1'] * 4
THREADS = len(INTERFACES)
MAX_MBIT = 200   # all connections together, 0 = no limit
FPS = 15         # speed of the animation, not of the sending
COLORS = b'0', b'F', b'F00', b'FF0', b'0F0', b'0FF', b'F0F'  # short = fast

if not {'-h', '--help'} & {*sys.argv}:     # the size of the canvas, asked before the others connect
    try:
        with socket.create_connection(SERVER, 2) as sock:
            sock.sendall(b'SIZE\n')
            _, w, h = sock.makefile().readline().split()
            CANVAS = int(w), int(h)
    except (OSError, ValueError) as e:
        print(f'no size from the server: {e}')

ticket = count()     # number of the next part, the first free connection takes it
due = 0              # when the data sent so far has used up MAX_MBIT
answers = None       # a list: what the server says goes into it

def send(nr, part):
    global due
    wait = 2
    while True:
        try:
            family, kind, proto, _, address = socket.getaddrinfo(*SERVER, type=socket.SOCK_STREAM)[0]
            with socket.socket(family, kind, proto) as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, INTERFACES[nr].encode())
                sock.setsockopt(socket.IPPROTO_TCP, 25, 1 << 19)     # TCP_NOTSENT_LOWAT: short queue, fresh pixels
                sock.settimeout(10)
                sock.connect(address)
                print(f'connection {nr} {INTERFACES[nr]}: established')
                for n, i in enumerate(ticket):
                    if n == 99:          # this connection works
                        wait = 2
                    data = part(i)       # made just before it is sent
                    sock.sendall(data)
                    if answers is not None:      # without waiting
                        answers.extend(s.recv(1 << 16) for s in select.select([sock], [], [], 0)[0])
                    if MAX_MBIT:
                        due = max(due, time.monotonic()) + len(data) / MAX_MBIT / 125_000
                        time.sleep(max(0, due - time.monotonic()))
        except OSError as e:
            print(f'connection {nr} {INTERFACES[nr]}: {e}, again in {wait} s')
            time.sleep(wait)
            wait = min(2 * wait, 30)

def run(part):
    signal.signal(signal.SIGINT, signal.SIG_DFL)     # Ctrl+C stops at once
    for nr in range(len(INTERFACES)):
        threading.Thread(target=send, args=(nr, part)).start()
