"""Synthetic ACQ fixture with the layout used by testfixtures.biosignal.writeAcq."""
import struct


def write_acq(path, samples=(-12, 8, 0)):
    header = bytearray(2956)
    struct.pack_into(">Iih", header, 2, 133, 2414, 3)
    struct.pack_into(">d", header, 16, .5)
    struct.pack_into(">h", header, 2398, 1)
    struct.pack_into(">i", header, 2414, 40)
    cursor = 2454
    for length, name, unit in ((154, b"Wave", b"mV"), (160, b"Reference", b"V"), (168, b"Derived", b"")):
        struct.pack_into(">i", header, cursor, length)
        header[cursor+6:cursor+6+len(name)] = name
        header[cursor+68:cursor+68+len(unit)] = unit
        struct.pack_into(">idd", header, cursor+88, len(samples), -.125, .25)
        struct.pack_into(">h", header, cursor+152, 1)
        cursor += length
    struct.pack_into(">i", header, cursor, 8)
    struct.pack_into(">6h", header, cursor + 8, 2, 2, 8, 1, 8, 0)
    with path.open("wb") as stream:
        stream.write(header)
        for index, sample in enumerate(samples, 1):
            stream.write(struct.pack(">hdd", int(sample), index / 4, -index))
