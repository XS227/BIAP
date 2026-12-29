#!/usr/bin/env python3
"""Reads the signing certificate fingerprint (APK signature scheme v2/v3) and checks the zip. usage: apk_info.py file.apk
Prints scheme, certificate SHA-256 and whether the central directory is intact. Does not verify the signature maths (use apksigner for that)."""
import hashlib, struct, sys, zipfile
p = sys.argv[1]; d = open(p, "rb").read()
print("zip test:", zipfile.ZipFile(p).testzip() or "ok")
eocd = d.rfind(b"PK\x05\x06"); cd_off = struct.unpack("<I", d[eocd + 16:eocd + 20])[0]
assert d[cd_off - 16:cd_off] == b"APK Sig Block 42", "no APK signing block (v1 only or unsigned)"
size = struct.unpack("<Q", d[cd_off - 24:cd_off - 16])[0]; blk = d[cd_off - size:cd_off - 24]
i = 0; found = False
while i < len(blk):
    n = struct.unpack("<Q", blk[i:i + 8])[0]; ident = struct.unpack("<I", blk[i + 8:i + 12])[0]; val = blk[i + 12:i + 8 + n]; i += 8 + n
    if ident in (0x7109871a, 0xf05368c0):                     # v2, v3
        rd = lambda b, o: (struct.unpack("<I", b[o:o + 4])[0], o + 4)
        _, o = rd(val, 0)                                      # signers length
        sl, o = rd(val, o); sg = val[o:o + sl]                 # first signer
        dl, o2 = rd(sg, 0); data = sg[o2:o2 + dl]
        dl2, q = rd(data, 0); q += dl2                         # skip digests
        cl, q = rd(data, q); certs = data[q:q + cl]
        c1, q = rd(certs, 0); cert = certs[q:q + c1]
        print("scheme:", "v2" if ident == 0x7109871a else "v3", "| signer cert SHA-256:", hashlib.sha256(cert).hexdigest()); found = True
print("signing block ok" if found else "no v2/v3 signature found")
