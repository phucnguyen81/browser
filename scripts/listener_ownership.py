import ctypes
import socket
import struct
from pathlib import Path


def owns_listener(system, host, port, pid):
    """Return True for the child, None while absent, or False for a conflict."""
    if system == "Windows":
        owners = windows_listener_pids(host, port)
        return owners == {pid} if owners else None

    process = Path("/proc") / str(pid)
    addresses = {f"{struct.unpack('=I', socket.inet_aton(host))[0]:08X}", "00000000"}
    endpoints = {f"{address}:{port:04X}" for address in addresses}
    inodes = set()
    for line in (process / "net/tcp").read_text().splitlines()[1:]:
        fields = line.split()
        if fields[1] in endpoints and fields[3] == "0A":
            inodes.add(f"socket:[{fields[9]}]")
    if not inodes:
        return None
    for fd in (process / "fd").iterdir():
        try:
            inodes.discard(str(fd.readlink()))
        except FileNotFoundError:
            continue
    return not inodes


def windows_listener_pids(host, port):
    get_table = ctypes.WinDLL("iphlpapi").GetExtendedTcpTable
    get_table.argtypes = (
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.c_int,
        ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32,
    )
    get_table.restype = ctypes.c_uint32
    size = ctypes.c_uint32()
    table = None
    for _ in range(4):
        # TCP_TABLE_OWNER_PID_LISTENER
        result = get_table(table, ctypes.byref(size), 0, socket.AF_INET, 3, 0)
        if result == 0:
            break
        if result != 122:  # ERROR_INSUFFICIENT_BUFFER
            raise ctypes.WinError(result)
        table = ctypes.create_string_buffer(size.value)
    else:
        raise ctypes.WinError(result)

    addresses = {socket.inet_aton(host), b"\x00" * 4}
    count, = struct.unpack_from("<I", table)
    return {
        pid
        for _, address, local_port, _, _, pid in struct.iter_unpack(
            "<I4sH2xIII", table[4:4 + count * 24]
        )
        if address in addresses and socket.ntohs(local_port) == port
    }
