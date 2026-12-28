import socket
import threading
import queue
import random
import time
from img2matrix import matrices, CENTER, RADIUS, PAD, WIDTH

# uses pixelmatrix to send commands to pixelflut server
# queue is fed in main process and send to sockets by threads
# image is moving and bouncing on the edges

data_queue = queue.Queue(maxsize=6) # <- - - ADJUSTME - images waiting to be sent, fewer = less delay

def main():
    server = 'your.pixelflut.server' # specify server + port
    port = 1234
    interfaces = [''] * 8 # SCALING - connections over each interface, '' = let the system choose; two: ['eth0'] * 8 + ['eth1'] * 4
    max_mbit = 0 # <- - - - - - - - - - - - - - POWER - limit for all connections together, less = less cpu, 0 = no limit
    res_x, res_y = read_size(server, port, interfaces[0]) or (1920, 1080) # size of the wall, if it does not answer: this one
    use_offset = False # True only if the server knows OFFSET (see its HELP)
    step = 2 # <- - - - - - - - - - - - - - - - MOVEMENT - how many pixels to move
    shift = 10 # <- - - - - - - - - - - - - - - PATH - up to so many pixels sideways at every bounce, 0 = always the same path
    turn_every = 15 # <- - - - - - - - - - - - - ROTATION - movements until it turns a bit, more = slower
    redraw_times = 3 # <- - - - - - - - - - - - COVERAGE - how many times image is sent to same position
    offset = (RADIUS, RADIUS) # middle of the ring
    direction_x = 1 # where to move to
    direction_y = 1

    # create commands for pixelflut server
    if use_offset:
        commands = create_commands(matrices[0])

    # launch threads
    threads = []
    for interface in interfaces:
        thread = threading.Thread(
            target=socket_worker,
            args=(server, port, interface, data_queue),
            daemon=True
        )
        thread.start()
        threads.append(thread)

    # feed queue
    moves = 0
    next_time = time.monotonic()
    while True:
        old_x, old_y = direction_x, direction_y
        offset, direction_x, direction_y = new_offset(
            offset, RADIUS, RADIUS, direction_x, direction_y, res_x, res_y, step
        )
        if direction_x != old_x: # left or right edge: shift up or down
            offset = offset[0], offset[1] + random.randint(-shift, shift)
        if direction_y != old_y: # upper or lower edge: shift left or right
            offset = offset[0] + random.randint(-shift, shift), offset[1]
        # the ring never leaves the canvas
        offset = min(max(offset[0], RADIUS), res_x - RADIUS), min(max(offset[1], RADIUS), res_y - RADIUS)
        position = offset[0] - CENTER[0], offset[1] - CENTER[1]
        if use_offset:
            command = f'OFFSET {position[0]} {position[1]}\n'.encode('utf-8') + commands
        else:
            rows = matrices[moves // turn_every % len(matrices)]
            command = create_commands(rows, position, res_x, res_y)
            moves += 1

        for _ in range(redraw_times): # every connection takes the next image as soon as it is free
            data_queue.put(command) # waits while the queue is full
            if max_mbit:
                next_time = max(next_time + len(command) * 8e-6 / max_mbit, time.monotonic() - 0.1)
                time.sleep(max(0, next_time - time.monotonic()))

def socket_worker(server, port, interface, data_queue):
    # send data to pixelflut server, connect again after an error
    while True:
        try:
            sock = connect(server, port, interface)
            print(f'Connection established. {interface}')
            while True:
                sock.sendall(data_queue.get())
        except OSError as error:
            print(f'{interface}: {error}, again in 2 s')
            time.sleep(2)

def read_size(server, port, interface):
    # ask the server for the size of the wall
    try:
        with connect(server, port, interface) as sock:
            sock.settimeout(2)
            sock.sendall(b'SIZE\n')
            _, x, y = sock.recv(100).split()
            return int(x), int(y)
    except (OSError, ValueError) as error:
        print(f'no size from the server: {error}')

def connect(server, port, interface):
    # connection over this network interface, IPv4 or IPv6
    family, kind, proto, _, address = socket.getaddrinfo(server, port, type=socket.SOCK_STREAM)[0]
    sock = socket.socket(family, kind, proto)
    if interface:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, interface.encode())
    sock.settimeout(10)
    sock.connect(address)
    return sock

def create_commands(rows, offset=(0, 0), res_x=None, res_y=None):
    # generate pixelflut commands from rows, moved by offset, without pixels outside of the canvas
    off_x, off_y = offset
    columns = [f'PX {x}'.encode() if res_x is None or 0 <= x < res_x else None
               for x in range(off_x - PAD, off_x - PAD + WIDTH)] + [b'']
    outside = None in columns
    commands = []
    for y, color, pick in rows:
        y += off_y
        if res_y is None or 0 <= y < res_y:
            row = pick(columns)
            if outside:
                row = [x for x in row if x is not None]
            commands.append(f' {y} {color}\n'.encode().join(row))
    return b''.join(commands)

def new_offset(offset, half_x, half_y, direction_x, direction_y, res_x, res_y, step):
    # check if border is touched, move and return new position
    if offset[0] <= half_x:
        direction_x = 1
    if offset[0] >= res_x - half_x:
        direction_x = -1
    if offset[1] <= half_y:
        direction_y = 1
    if offset[1] >= res_y - half_y:
        direction_y = -1
    return (
        int(offset[0] + step * direction_x),
        int(offset[1] + step * direction_y)
    ), direction_x, direction_y

if __name__ == '__main__':
    main()
