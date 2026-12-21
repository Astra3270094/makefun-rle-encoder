import os
from operator import eq

# Pair table: PAIR[(letter - 97) * 20 + count] == b"<letter><count>" for
# counts 0..19, which covers almost every run in practice. Longer runs
# fall back to formatting the count directly.
PAIR = [bytes([c]) + str(n).encode() for c in range(97, 123) for n in range(20)]


def encode_loop(data):
    """Tight byte loop with a precomputed pair table."""
    if not data:
        return b""
    out = []
    append = out.append
    pair = PAIR
    prev = data[0]
    base = (prev - 97) * 20
    n = 1
    for c in data[1:]:
        if c == prev:
            n += 1
        else:
            append(pair[base + n] if n < 20 else bytes([prev]) + str(n).encode())
            prev = c
            base = (c - 97) * 20
            n = 1
    append(pair[base + n] if n < 20 else bytes([prev]) + str(n).encode())
    return b"".join(out)


def encode_sparse(data):
    """Interleave a '1' after every letter (C-speed slice assignment),
    then let one regex pass collapse the runs longer than 1. Wins when
    almost every run has length 1, so the callback rarely fires."""
    import re

    table = {
        bytes([c, 49]) * k: bytes([c]) + str(k).encode()
        for c in range(97, 123)
        for k in range(2, 10)
    }
    buf = bytearray(len(data) * 2)
    buf[0::2] = data
    buf[1::2] = b"1" * len(data)
    pattern = re.compile(rb"(?P<c>[a-z])1(?:(?P=c)1)+")
    return pattern.sub(
        lambda m: table.get(m[0])
        or m.group(1) + str(len(m[0]) // 2).encode(),
        bytes(buf),
    )


def _chunk_info(b):
    """Summarise an 8-byte chunk: first run, encoded middle runs, last run.
    middle is None when the chunk is a single run."""
    runs = []
    prev = b[0]
    n = 1
    for c in b[1:]:
        if c == prev:
            n += 1
        else:
            runs.append((prev, n))
            prev = c
            n = 1
    runs.append((prev, n))
    if len(runs) == 1:
        return (prev, n, None, prev, n)
    middle = b"".join(PAIR[(c - 97) * 20 + k] for c, k in runs[1:-1])
    return (runs[0][0], runs[0][1], middle, runs[-1][0], runs[-1][1])


def encode_chunked(data):
    """Cache the encoding of each 8-byte chunk (read as one uint64).
    Wins on two-letter data, where chunks repeat constantly."""
    pair = PAIR
    cache = {}
    out = []
    append = out.append
    cur_c = -1
    cur_n = 0
    nfull = len(data) // 8 * 8
    for chunk in memoryview(data)[:nfull].cast("Q"):
        info = cache.get(chunk)
        if info is None:
            info = _chunk_info(chunk.to_bytes(8, "little"))
            cache[chunk] = info
        first_c, first_n, middle, last_c, last_n = info
        if first_c == cur_c:
            cur_n += first_n
        else:
            if cur_n:
                append(
                    pair[(cur_c - 97) * 20 + cur_n]
                    if cur_n < 20
                    else bytes([cur_c]) + str(cur_n).encode()
                )
            cur_c = first_c
            cur_n = first_n
        if middle is not None:
            append(
                pair[(cur_c - 97) * 20 + cur_n]
                if cur_n < 20
                else bytes([cur_c]) + str(cur_n).encode()
            )
            if middle:
                append(middle)
            cur_c = last_c
            cur_n = last_n
    for c in data[nfull:]:
        if c == cur_c:
            cur_n += 1
        else:
            if cur_n:
                append(
                    pair[(cur_c - 97) * 20 + cur_n]
                    if cur_n < 20
                    else bytes([cur_c]) + str(cur_n).encode()
                )
            cur_c = c
            cur_n = 1
    if cur_n:
        append(
            pair[(cur_c - 97) * 20 + cur_n]
            if cur_n < 20
            else bytes([cur_c]) + str(cur_n).encode()
        )
    return b"".join(out)


def encode(data):
    n = len(data)
    if n == 0:
        return b""
    if data == data[:1] * n:
        return data[:1] + str(n).encode()
    sample = data[:32768]
    doubles = sum(map(eq, sample, sample[1:]))
    if doubles * 10 < len(sample):
        # Fewer than ~10% of positions continue a run: most runs are
        # length 1, so interleave + regex collapse is fastest.
        return encode_sparse(data)
    if n > 50000 and len(set(data[:4096])) <= 2:
        try:
            return encode_chunked(data)
        except (ValueError, TypeError):
            pass
    return encode_loop(data)


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    name = os.listdir(in_dir)[0]
    with open(os.path.join(in_dir, name), "rb") as f:
        data = f.read()
    data = data.rstrip(b"\r\n")
    result = encode(data)
    out_name = name[:-3] + ".out" if name.endswith(".in") else name + ".out"
    with open(os.path.join(out_dir, out_name), "wb") as f:
        f.write(result + b"\n")


if __name__ == "__main__":
    main()
