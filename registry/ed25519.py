"""Ed25519 signatures (RFC 8032 section 5.1), written from the RFC's mathematics in the standard library.

    sign(seed, message) -> 64-byte signature
    verify(public, message, signature) -> bool
    public_key(seed) -> 32-byte public key

`seed` is the 32-byte private key of RFC 8032 section 5.1.5. Points use extended homogeneous coordinates
(X, Y, Z, T) with x = X/Z, y = Y/Z, x*y = T/Z (RFC 8032 section 5.1.4). Verification uses the cofactorless
equation [S]B = R + [k]A, which section 5.1.7 allows, and rejects non-canonical S (S >= L) and non-canonical point
encodings (y >= p).

Python integers are not constant-time: timing may leak information about the private key to an observer who can
measure many signing operations precisely. Use this for the registry's own witness signatures and for players'
keys on their own machines, not where an attacker can time the signer.
"""
import hashlib

P = 2 ** 255 - 19
L = 2 ** 252 + 27742317777372353535851937790883648493  # order of the base point
D = -121665 * pow(121666, -1, P) % P
SQRT_M1 = pow(2, (P - 1) // 4, P)
IDENTITY = (0, 1, 1, 0)


def _sha512_int(data):
    return int.from_bytes(hashlib.sha512(data).digest(), "little")


def _add(p1, p2):
    # RFC 8032 section 5.1.4, addition in extended coordinates (a = -1).
    x1, y1, z1, t1 = p1
    x2, y2, z2, t2 = p2
    a = (y1 - x1) * (y2 - x2) % P
    b = (y1 + x1) * (y2 + x2) % P
    c = t1 * 2 * D * t2 % P
    d = z1 * 2 * z2 % P
    e, f, g, h = b - a, d - c, d + c, b + a
    return (e * f % P, g * h % P, f * g % P, e * h % P)


def _mul(s, point):
    q = IDENTITY
    while s > 0:
        if s & 1:
            q = _add(q, point)
        point = _add(point, point)
        s >>= 1
    return q


def _equal(p1, p2):
    # x1/z1 == x2/z2 and y1/z1 == y2/z2
    return ((p1[0] * p2[2] - p2[0] * p1[2]) % P == 0 and
            (p1[1] * p2[2] - p2[1] * p1[2]) % P == 0)


def _recover_x(y, sign):
    # RFC 8032 section 5.1.3, steps 2-4.
    if y >= P:
        return None
    x2 = (y * y - 1) * pow(D * y * y + 1, -1, P) % P
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (P + 3) // 8, P)
    if (x * x - x2) % P != 0:
        x = x * SQRT_M1 % P
    if (x * x - x2) % P != 0:
        return None
    if (x & 1) != sign:
        x = P - x
    return x


_GY = 4 * pow(5, -1, P) % P
_GX = _recover_x(_GY, 0)
BASE = (_GX, _GY, 1, _GX * _GY % P)


def _encode(point):
    zinv = pow(point[2], -1, P)
    x = point[0] * zinv % P
    y = point[1] * zinv % P
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def _decode(data):
    if len(data) != 32:
        return None
    y = int.from_bytes(data, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    x = _recover_x(y, sign)
    if x is None:
        return None
    return (x, y, 1, x * y % P)


def _expand(seed):
    if not isinstance(seed, (bytes, bytearray)) or len(seed) != 32:
        raise ValueError("an Ed25519 private key (seed) is 32 bytes")
    h = hashlib.sha512(seed).digest()
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:]


def public_key(seed):
    a, _ = _expand(seed)
    return _encode(_mul(a, BASE))


def sign(seed, message):
    a, prefix = _expand(seed)
    public = _encode(_mul(a, BASE))
    r = _sha512_int(prefix + message) % L
    rs = _encode(_mul(r, BASE))
    k = _sha512_int(rs + public + message) % L
    s = (r + k * a) % L
    return rs + s.to_bytes(32, "little")


def verify(public, message, signature):
    if len(public) != 32 or len(signature) != 64:
        return False
    a = _decode(public)
    if a is None:
        return False
    rs = signature[:32]
    r = _decode(rs)
    if r is None:
        return False
    s = int.from_bytes(signature[32:], "little")
    if s >= L:
        return False
    k = _sha512_int(rs + public + message) % L
    return _equal(_mul(s, BASE), _add(r, _mul(k, a)))
