"""Text-safe, byte-exact transport for indexed synthetic Native graph files."""

import argparse
import base64
import hashlib
import json
import struct
import zlib
from pathlib import Path


def emit_records(directory, count):
    for i in range(count):
        source = directory / f"{i:08d}.pkl"
        raw = source.read_bytes()
        if not raw or len(raw) > 65535:
            raise ValueError("Invalid Native graph record size")
        yield struct.pack(">H", len(raw)) + raw


def pack(directory, count, archive):
    if len(list(directory.glob("*.pkl"))) != count:
        raise ValueError("Native graph file count differs")
    compressor = zlib.compressobj(9)
    h = hashlib.sha256()
    pieces = []
    for record in emit_records(directory, count):
        h.update(record)
        pieces.append(compressor.compress(record))
    pieces.append(compressor.flush())
    data = {"format": "synthetic-native-graph-bundle-v1", "frame_count": count,
            "record_stream_sha256": h.hexdigest(), "compression": "zlib-9",
            "path_pattern": "{frame:08d}.pkl",
            "compressed_b64": base64.b64encode(b"".join(pieces)).decode("ascii")}
    archive.write_text(json.dumps(data, separators=(",", ":")) + "\n")


def unpack(archive, directory):
    data = json.loads(archive.read_text())
    count = data.get("frame_count")
    if (data.get("format") != "synthetic-native-graph-bundle-v1" or
            data.get("compression") != "zlib-9" or
            data.get("path_pattern") != "{frame:08d}.pkl" or
            not isinstance(count, int) or count < 1):
        raise ValueError("Native graph bundle metadata differs")
    encoded = base64.b64decode(data["compressed_b64"], validate=True)
    decoder = zlib.decompressobj()
    stream = decoder.decompress(encoded) + decoder.flush()
    if not decoder.eof or decoder.unused_data:
        raise ValueError("Incomplete or extra Native graph stream")
    if hashlib.sha256(stream).hexdigest() != data["record_stream_sha256"]:
        raise ValueError("Native graph stream hash differs")
    cursor = 0
    directory.mkdir(parents=True, exist_ok=True)
    for i in range(count):
        if cursor + 2 > len(stream):
            raise ValueError("Native graph stream truncated")
        size = struct.unpack(">H", stream[cursor:cursor + 2])[0]
        cursor += 2
        if size == 0 or cursor + size > len(stream):
            raise ValueError("Native graph record truncated")
        (directory / f"{i:08d}.pkl").write_bytes(stream[cursor:cursor + size])
        cursor += size
    if cursor != len(stream):
        raise ValueError("Extra Native graph records")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("pack", "unpack"))
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--count", type=int)
    args = parser.parse_args()
    if args.mode == "pack":
        if args.count is None or args.count < 1:
            parser.error("pack requires positive --count")
        pack(args.directory, args.count, args.archive)
    else:
        if ".runtime-work" not in args.directory.resolve().parts:
            parser.error("unpack requires --directory under .runtime-work")
        unpack(args.archive, args.directory)


if __name__ == "__main__":
    main()
