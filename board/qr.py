"""Makes the QR codes on the status panel. Handles web addresses of up to 78 characters, which is all they need."""

# version: (data bytes, error-correction bytes), at level L, where everything fits in one block
SIZES = {1: (19, 7), 2: (34, 10), 3: (55, 15), 4: (80, 20)}
MASKS = (lambda x, y: (x + y) % 2, lambda x, y: y % 2, lambda x, y: x % 3, lambda x, y: (x + y) % 3, lambda x, y: (x // 3 + y // 2) % 2,
         lambda x, y: x * y % 2 + x * y % 3, lambda x, y: (x * y % 2 + x * y % 3) % 2, lambda x, y: ((x + y) % 2 + x * y % 3) % 2)


def times(a, b):
    """Multiplies in the field that QR error correction uses."""
    out = 0
    for i in range(7, -1, -1):
        out = (out << 1) ^ ((out >> 7) * 0x11D) ^ ((b >> i & 1) * a)
    return out


def correction(data, count):
    poly, root = [0] * (count - 1) + [1], 1
    for _ in range(count):
        poly = [times(c, root) ^ (poly[i + 1] if i + 1 < count else 0) for i, c in enumerate(poly)]
        root = times(root, 2)
    left = [0] * count
    for b in data:
        factor = b ^ left[0]
        left = [c ^ times(poly[i], factor) for i, c in enumerate(left[1:] + [0])]
    return left


def matrix(text):
    """Rows of True for dark squares, without the white border. None if the text is too long."""
    data = text.encode()
    version = next((v for v, (room, _) in SIZES.items() if len(data) <= room - 2), None)
    if not version:
        return None
    room, extra = SIZES[version]
    bits = f"0100{len(data):08b}" + "".join(f"{b:08b}" for b in data) + "0000"
    whole = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    whole += [(0xEC, 0x11)[i % 2] for i in range(room - len(whole))]
    stream = "".join(f"{b:08b}" for b in whole + correction(whole, extra))

    size = 17 + 4 * version
    grid, fixed = [[False] * size for _ in range(size)], [[False] * size for _ in range(size)]

    def put(x, y, dark):
        if 0 <= x < size and 0 <= y < size:
            grid[y][x], fixed[y][x] = bool(dark), True

    for i in range(size):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
        for dx in range(-4, 5):
            for dy in range(-4, 5):
                put(cx + dx, cy + dy, max(abs(dx), abs(dy)) not in (2, 4))
    if version > 1:
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                put(size - 7 + dx, size - 7 + dy, max(abs(dx), abs(dy)) != 1)

    def label(mask):
        value = rest = 1 << 3 | mask
        for _ in range(10):
            rest = (rest << 1) ^ ((rest >> 9) * 0x537)
        value = (value << 10 | rest) ^ 0x5412
        bit = [value >> i & 1 for i in range(15)]
        for i in range(15):
            put(*((8, i) if i < 6 else (8, i + 1) if i < 8 else (7, 8) if i == 8 else (14 - i, 8)), bit[i])
            put(*((size - 1 - i, 8) if i < 8 else (8, size - 15 + i)), bit[i])
        put(8, size - 8, True)

    label(0)   # keeps its squares free while the data goes in
    at, up = 0, True
    for right in range(size - 1, 0, -2):
        right -= right <= 6
        for y in range(size - 1, -1, -1) if up else range(size):
            for x in (right, right - 1):
                if not fixed[y][x]:
                    grid[y][x] = at < len(stream) and stream[at] == "1"
                    at += 1
        up = not up

    def finished(mask):
        label(mask)
        return [[grid[y][x] != (not fixed[y][x] and MASKS[mask](x, y) == 0) for x in range(size)] for y in range(size)]

    def busy(m):
        """Lower is easier to scan: few long runs and few solid blocks."""
        runs = sum(len(set(line[i:i + 5])) == 1 for line in m + list(zip(*m)) for i in range(size - 4))
        return 3 * runs + 3 * sum(m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1] for y in range(size - 1) for x in range(size - 1))

    return min((finished(mask) for mask in range(8)), key=busy)


def shapes(m):
    """The code as (dots, rounded squares), which looks softer than hard squares and scans just as well.

    A dot is (x, y). A rounded square is (x, y, side, corner, dark), for the three big corners, from back to front.
    """
    n = len(m)
    corners = (0, 0), (n - 7, 0), (0, n - 7)
    dots = [(x, y) for y, line in enumerate(m) for x, dark in enumerate(line) if dark and not any(a <= x < a + 7 and b <= y < b + 7 for a, b in corners)]
    return dots, [(a + i, b + i, 7 - 2 * i, r, dark) for a, b in corners for i, r, dark in ((0, 2, True), (1, 1.2, False), (2, .9, True))]


def svg(text, soft=False):
    """Black on white for the admin page. soft gives the look of the status panel."""
    m = matrix(text)
    if soft:
        dots, squares = shapes(m)
        side, light, dark = len(m) + 6, "#b9c4d3", "#061833"
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {side} {side}"><rect width="{side}" height="{side}" rx="3" fill="{light}"/><g fill="{dark}" transform="translate(3 3)">'
                + "".join(f'<circle cx="{x + .5}" cy="{y + .5}" r=".46"/>' for x, y in dots)
                + "".join(f'<rect x="{x}" y="{y}" width="{s}" height="{s}" rx="{r}"{"" if d else f" fill={chr(34)}{light}{chr(34)}"}/>' for x, y, s, r, d in squares) + "</g></svg>")
    path = "".join(f"M{x + 4} {y + 4}h1v1h-1z" for y, line in enumerate(m) for x, dark in enumerate(line) if dark)
    side = len(m) + 8
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {side} {side}" shape-rendering="crispEdges"><path fill="#fff" d="M0 0h{side}v{side}H0z"/><path d="{path}"/></svg>'
