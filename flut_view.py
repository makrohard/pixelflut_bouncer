"""Reads the whole wall and shows it as a picture. Example: python3 flut_view.py --refresh 5"""
import argparse, re, socket, threading, time, tkinter
import numpy as np
from PIL import Image, ImageTk

SERVER = 'your.pixelflut.server', 1234
LINKS = {'': 4}    # adapter: connections, 8 at most, together with the other programs there; '' = the system chooses
ASK = 1000               # pixels in one question
AHEAD = 16000            # pixels asked and not answered yet, per connection; too many = answers get lost

def connect(link):
    family, kind, proto, _, address = socket.getaddrinfo(*SERVER, type=socket.SOCK_STREAM)[0]
    sock = socket.socket(family, kind, proto)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, link.encode())
    sock.settimeout(3)
    sock.connect(address)
    return sock

def read(nr, questions):
    # one connection: asks and reads until no question is left
    waiting, rest = 0, b''
    try:
        socks[nr] = sock = socks[nr] or connect(links[nr])
        sock.settimeout(.3)
        while True:
            while waiting < AHEAD and (question := next(questions, None)):
                sock.sendall(question)
                waiting += question.count(b'\n')
            if waiting <= 0:
                return
            time.sleep(.01)              # a few big pieces instead of many small ones: less CPU
            try:
                data = sock.recv(1 << 18)
            except TimeoutError:         # the rest got lost
                waiting = 0
                continue
            if not data:
                raise OSError('closed by the server')
            data, _, rest = (rest + data.replace(b'\0', b'')).rpartition(b'\n')     # the server ends its lines with a zero byte
            waiting -= data.count(b'\n') + 1
            if found := re.findall(rb'^PX \d+ \d+ \w{6}$', data, re.M):         # only whole lines
                text = np.frombuffer(b'\n'.join(found) + b'\n', np.uint8).copy()
                colors = np.flatnonzero(text == 10)[:, None] + np.arange(-6, 0)     # the last 6 characters of every line
                rgb = bytes.fromhex(text[colors].tobytes().decode())
                text[colors] = 32
                x, y = np.fromstring(text.tobytes().replace(b'PX', b''), int, sep=' ').reshape(-1, 2).T
                ok = (x < W) & (y < H)
                x, y = x // args.step, y // args.step
                wall[y[ok], x[ok]] = np.frombuffer(rgb, np.uint8).reshape(-1, 3)[ok]
                seen[y[ok], x[ok]] = True
    except OSError as e:
        print(f'connection {nr} {links[nr]}: {e}')
        socks[nr] = None
        time.sleep(2)

def scan():
    # the whole wall from top to bottom; what got lost is asked again
    seen[:] = False
    lines = everything
    for _ in range(9):
        questions = iter([b''.join(lines[i:i + ASK]) for i in range(0, len(lines), ASK)])
        threads = [threading.Thread(target=read, args=(nr, questions), daemon=True) for nr in range(len(links))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        lines = [everything[i] for i in np.flatnonzero(~seen)]
        if not lines:
            break
    return len(lines)

def work():
    global status
    while True:
        begin = time.monotonic()
        missing = scan()
        seconds = time.monotonic() - begin
        status = f'{time.strftime("%H:%M:%S")}, read in {seconds:.1f} s' + f', {missing} pixels missing' * bool(missing)
        print(status)
        if args.save:
            picture().save(args.save)
        if args.refresh is None:
            break
        time.sleep(max(0, args.refresh - seconds))

def picture():
    # as big as the wall, every pixel that was read as a square
    return Image.fromarray(wall).resize((W, H), Image.NEAREST)

def show():
    global photo                         # else tkinter loses it
    img = picture()
    img.thumbnail((root.winfo_screenwidth(), root.winfo_screenheight() - 100))
    photo = ImageTk.PhotoImage(img)
    label.config(image=photo)
    root.title(f'wall {status}')
    root.after(300, show)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', metavar='SECONDS', type=float, help='read again every so often, 0 = all the time; without it: once')
    parser.add_argument('--step', metavar='N', type=int, default=1, help='read only every Nth pixel in both directions: 4 = 16 times fewer')
    parser.add_argument('--save', metavar='FILE', help='write the picture to a file, for example wall.png')
    parser.add_argument('--no-window', action='store_true', help='only with --save')
    args = parser.parse_args()
    links = [name for name, n in LINKS.items() for _ in range(n)]
    socks = [None] * len(links)
    status = 'reading ...'
    with connect(links[0]) as sock:
        sock.sendall(b'SIZE\n')
        W, H = map(int, sock.makefile().readline().split()[1:])
    everything = [b'PX %d %d\n' % (x, y) for y in range(0, H, args.step) for x in range(0, W, args.step)]
    size = len(range(0, H, args.step)), len(range(0, W, args.step))
    wall, seen = np.zeros((*size, 3), np.uint8), np.zeros(size, bool)
    if args.no_window:
        work()
    else:
        root = tkinter.Tk()
        label = tkinter.Label(root, bg='black')
        label.pack()
        threading.Thread(target=work, daemon=True).start()
        show()
        root.mainloop()
