"""Draws the sky stadium and writes it as build/arena_blocks.h: runs of blocks relative to the middle of the pitch.

Usage: py tools/make_arena.py [--count]

x runs from the player's side (-) to the opponent's (+), z from the far stands (-) to the open side the camera looks from (+),
y 0 is the pitch (one stands on y 1). Block numbers: data/blocks.bin of the editor; colours 1..18 are the game's paint.
"""
import math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
GRASS, MARBLE, DARK_MARBLE, CIRCLE, NEON, CYBER, LIGHT, PAINTED, ROUGH = 407, 402, 274, 350, 306, 305, 269, 300, 307
WHITE_ROCK, CLIFF, GOLD, GOLD2, IRON, DIGITAL, BALL, GLOW, MODERN, CARPET = 8, 209, 64, 65, 309, 518, 415, 113, 308, 303
RED, BLUE, YELLOW, GREY, NAVY, WHITE = 2, 3, 4, 16, 15, 0

cells = {}


def put(x, y, z, block, colour=0):
    cells[(x, y, z)] = block | colour << 11


def box(x0, y0, z0, x1, y1, z1, block, colour=0):
    for y in range(y0, y1 + 1):
        for z in range(z0, z1 + 1):
            for x in range(x0, x1 + 1):
                put(x, y, z, block, colour)


def inside(x, z, rx, rz):
    return (x / rx) ** 2 + (z / rz) ** 2 <= 1.0


RX, RZ = 23.5, 17.5          # the whole platform
PX, PZ = 12, 8               # the pitch, half


def platform():
    for x in range(-24, 25):
        for z in range(-18, 19):
            if not inside(x, z, RX, RZ):
                continue
            edge = not inside(x, z, RX - 1.2, RZ - 1.2)
            put(x, 0, z, NEON if edge else MARBLE)
            put(x, -1, z, MODERN, NAVY if edge else 0)
            for d, (kx, kz) in enumerate(((0.86, 0.86), (0.66, 0.66), (0.4, 0.4)), 2):     # a floating rock underneath
                if inside(x, z, RX * kx, RZ * kz):
                    put(x, -d, z, CLIFF)


def pitch():
    for x in range(-PX, PX + 1):
        for z in range(-PZ, PZ + 1):
            if abs(x) == PX and abs(z) == PZ:
                continue                                                             # rounded corners
            line = abs(x) == PX or abs(z) == PZ or (abs(x) == PX - 1 and abs(z) == PZ - 1)
            put(x, 0, z, PAINTED if line else GRASS, 0)
    for x in range(-5, 6):                                                           # the Poke Ball in the middle
        for z in range(-5, 6):
            r = math.hypot(x, z)
            if r > 4.3:
                continue
            if r > 3.3 or (x == 0 and r > 1.6):
                put(x, 0, z, PAINTED, GREY)
            elif r <= 1.6:
                put(x, 0, z, PAINTED if r <= 0.9 else PAINTED, WHITE if r <= 0.9 else GREY)
            else:
                put(x, 0, z, PAINTED, RED if x > 0 else BLUE)
    for side in (-1, 1):                                                             # where the Pokemon stand, the trainers behind them
        colour = BLUE if side < 0 else RED
        for z in (-3, 3):
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    if abs(dx) + abs(dz) == 2:
                        continue
                    put(side * 6 + dx, 0, z + dz, CIRCLE)
        box(min(side * 14, side * 16), 0, -2, max(side * 14, side * 16), 0, 2, CARPET, 0)
        for z in (-3, 3):
            for x in (14, 16):
                put(side * x, 1, z, PAINTED, colour)


def stands():
    for x in range(-24, 25):
        for z in range(-18, 19):
            if not inside(x, z, RX - 0.9, RZ - 0.9) or z > 4:
                continue
            # how far behind the track: rows rise one block at a time, round the far side
            d = max((math.hypot(x / 17.5, z / 11.5) - 1.0) * 14.0, 0)
            row = int(d / 1.45) if abs(x) < 19 or z < 2 else 0
            row = min(row, 4)
            if row <= 0 or (abs(x) >= 14 and abs(z) <= 3):
                continue
            aisle = x in (-9, 9, 0) or (abs(x) > 16 and z in (-6,))
            colour = BLUE if x < 0 else RED
            for y in range(1, row + 1):
                put(x, y, z, ROUGH)
            put(x, row, z, MARBLE if aisle else PAINTED, 0 if aisle else (colour if (row + x) % 2 or row % 2 else YELLOW if row == 4 else colour))


def screen():
    z = -17
    box(-7, 1, z, 7, 5, z, IRON)
    box(-7, 5, z, 7, 12, z, GOLD2)
    box(-6, 6, z, 6, 11, z, DIGITAL)
    for x in range(-2, 3):                                                           # a Poke Ball on the screen
        for y in range(-2, 3):
            r = math.hypot(x, y)
            if r <= 2.4:
                put(x, 8 + y, z, PAINTED, GREY if y == 0 and r > 0.5 else WHITE if y <= 0 else RED)


def towers():
    for sx in (-1, 1):
        for x, z in ((19, -9), (19, 9)):
            x *= sx
            box(x, 1, z, x, 9, z, IRON)
            box(x - 1, 10, z, x + 1, 11, z, LIGHT)
            put(x, 12, z, GOLD)
    for x in range(-20, 21, 5):                                                      # lamps on the open side's low wall
        for z in range(9, 18):
            if inside(x, z, RX - 1.2, RZ - 1.2) and not inside(x, z + 1, RX - 1.2, RZ - 1.2):
                put(x, 1, z, LIGHT)


platform()
pitch()
stands()
screen()
towers()


def main():
    xs, ys, zs = zip(*cells)
    rows = {}
    for (x, y, z), b in cells.items():
        rows.setdefault((y, z), {})[x] = b
    runs = []
    for (y, z), row in sorted(rows.items()):
        x = min(row)
        while x <= max(row):
            if x not in row:
                x += 1
                continue
            n = 1
            while row.get(x + n) == row[x] and n < 255:
                n += 1
            runs.append((x, y, z, n, row[x]))
            x += n
    out = ['/* Generated by tools/make_arena.py: do not edit. */', '#pragma once',
           f'enum {{ ARENA_X0 = {min(xs)}, ARENA_X1 = {max(xs)}, ARENA_Y0 = {min(ys)}, ARENA_Y1 = {max(ys)}, ARENA_Z0 = {min(zs)}, ARENA_Z1 = {max(zs)}, ARENA_CELLS = {len(cells)} }};',
           'static const struct { signed char x, y, z; unsigned char n; unsigned short block; } ARENA[] = {   /* from x on, n cells of this block (colour in bits 11..15) */']
    out += ['    ' + ' '.join('{%d, %d, %d, %d, %d},' % r for r in runs[i:i + 8]) for i in range(0, len(runs), 8)]
    out += ['};', '']
    os.makedirs(os.path.join(HERE, '..', 'build'), exist_ok=True)
    with open(os.path.join(HERE, '..', 'build', 'arena_blocks.h'), 'w', encoding='ascii', newline='\n') as f:
        f.write('\n'.join(out))
    print(len(cells), 'cells', len(runs), 'runs', 'x', min(xs), max(xs), 'y', min(ys), max(ys), 'z', min(zs), max(zs))


if __name__ == '__main__':
    main()
