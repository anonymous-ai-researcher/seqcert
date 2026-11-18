"""Minimal reader/writer for binary AIGER 1.9 (latches with init values).

Only the features ABC emits are supported: header 'aig M I L O A', latch
lines 'next [init]', output lines, delta-encoded AND gates and an optional
symbol table. Bad/constraint/justice/fairness sections are not supported.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple


DC = 2  # uninitialised latch


@dataclass
class Aig:
    num_inputs: int = 0
    # latches: list of (next_literal, init) with init in {0, 1, DC}; DC (= 2)
    # is AIGER's "uninitialised" (init literal equal to the latch literal)
    latches: List[Tuple[int, int]] = field(default_factory=list)
    outputs: List[int] = field(default_factory=list)
    # ands: list of (lhs, rhs0, rhs1), lhs even, lhs > rhs0 >= rhs1
    ands: List[Tuple[int, int, int]] = field(default_factory=list)
    input_names: List[str] = field(default_factory=list)
    latch_names: List[str] = field(default_factory=list)
    output_names: List[str] = field(default_factory=list)

    @property
    def max_var(self) -> int:
        return self.num_inputs + len(self.latches) + len(self.ands)

    def input_var(self, i: int) -> int:
        return 1 + i

    def latch_var(self, i: int) -> int:
        return 1 + self.num_inputs + i


def _read_uint(data: bytes, pos: int) -> Tuple[int, int]:
    x, shift = 0, 0
    while True:
        b = data[pos]
        pos += 1
        x |= (b & 0x7F) << shift
        if not (b & 0x80):
            return x, pos
        shift += 7


def _write_uint(x: int) -> bytes:
    out = bytearray()
    while x & ~0x7F:
        out.append((x & 0x7F) | 0x80)
        x >>= 7
    out.append(x)
    return bytes(out)


def _readline(data: bytes, pos: int) -> Tuple[str, int]:
    end = data.index(b"\n", pos)
    return data[pos:end].decode(), end + 1


def read_aiger(path: str) -> Aig:
    data = open(path, "rb").read()
    line, pos = _readline(data, 0)
    parts = line.split()
    if parts[0] != "aig":
        raise ValueError(f"{path}: only binary AIGER ('aig') is supported")
    m, i, l, o, a = map(int, parts[1:6])
    if len(parts) > 6 and any(int(x) for x in parts[6:]):
        raise ValueError(f"{path}: B/C/J/F sections are not supported")
    aig = Aig(num_inputs=i)
    for k in range(l):
        line, pos = _readline(data, pos)
        f = line.split()
        nxt = int(f[0])
        init = int(f[1]) if len(f) > 1 else 0
        if len(f) > 1 and init not in (0, 1):
            # init == own literal means uninitialised. Keep it as DC so that
            # rewriting the file never changes the circuit's semantics.
            init = DC
        aig.latches.append((nxt, init))
    for k in range(o):
        line, pos = _readline(data, pos)
        aig.outputs.append(int(line.split()[0]))
    lhs = 2 * (i + l + 1)
    for k in range(a):
        d0, pos = _read_uint(data, pos)
        d1, pos = _read_uint(data, pos)
        r0 = lhs - d0
        r1 = r0 - d1
        aig.ands.append((lhs, r0, r1))
        lhs += 2
    aig.input_names = [f"i{k}" for k in range(i)]
    aig.latch_names = [f"l{k}" for k in range(l)]
    aig.output_names = [f"o{k}" for k in range(o)]
    # symbol table
    while pos < len(data):
        if data[pos:pos + 1] == b"c":
            break
        try:
            line, pos = _readline(data, pos)
        except ValueError:
            break
        if not line:
            continue
        kind, rest = line[0], line[1:]
        idx_str, _, name = rest.partition(" ")
        idx = int(idx_str)
        if kind == "i" and idx < i:
            aig.input_names[idx] = name
        elif kind == "l" and idx < l:
            aig.latch_names[idx] = name
        elif kind == "o" and idx < o:
            aig.output_names[idx] = name
    assert m >= aig.max_var
    return aig


def write_aiger(aig: Aig, path: str, comment: Optional[str] = None) -> None:
    i, l, o, a = aig.num_inputs, len(aig.latches), len(aig.outputs), len(aig.ands)
    m = i + l + a
    out = bytearray(f"aig {m} {i} {l} {o} {a}\n".encode())
    for k, (nxt, init) in enumerate(aig.latches):
        if init == DC:
            init = 2 * aig.latch_var(k)  # AIGER 1.9: own literal = uninitialised
        out += (f"{nxt} {init}\n" if init else f"{nxt}\n").encode()
    for lit in aig.outputs:
        out += f"{lit}\n".encode()
    expected = 2 * (i + l + 1)
    for lhs, r0, r1 in aig.ands:
        if lhs != expected:
            raise ValueError("AND gates must be numbered consecutively")
        if not (lhs > r0 >= r1):
            raise ValueError(f"bad AND ordering {lhs} {r0} {r1}")
        out += _write_uint(lhs - r0) + _write_uint(r0 - r1)
        expected += 2
    for k, n in enumerate(aig.input_names):
        out += f"i{k} {n}\n".encode()
    for k, n in enumerate(aig.latch_names):
        out += f"l{k} {n}\n".encode()
    for k, n in enumerate(aig.output_names):
        out += f"o{k} {n}\n".encode()
    if comment:
        out += b"c\n" + comment.encode() + b"\n"
    with open(path, "wb") as fh:
        fh.write(out)


def simulate(aig: Aig, input_seq: List[List[int]]) -> List[List[int]]:
    """Cycle-accurate simulation from the init state; returns output values."""
    val = [0] * (aig.max_var + 1)
    if any(init == DC for _, init in aig.latches):
        raise ValueError("simulate(): circuit has uninitialised (DC) latches")
    state = [init for _, init in aig.latches]

    def lit(x: int) -> int:
        return val[x >> 1] ^ (x & 1)

    res = []
    for vec in input_seq:
        for k in range(aig.num_inputs):
            val[aig.input_var(k)] = vec[k]
        for k in range(len(aig.latches)):
            val[aig.latch_var(k)] = state[k]
        for lhs, r0, r1 in aig.ands:
            val[lhs >> 1] = lit(r0) & lit(r1)
        res.append([lit(x) for x in aig.outputs])
        state = [lit(nxt) for nxt, _ in aig.latches]
    return res
