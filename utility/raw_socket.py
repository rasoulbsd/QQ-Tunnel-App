import random
import socket
import struct
import sys


def create_raw_socket() -> socket.socket:
    if sys.platform == "win32":
        raise OSError("Raw socket IP spoofing is not supported on Windows. Use Linux with root or CAP_NET_RAW.")
    s = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_RAW)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_HDRINCL, 1)
    s.setblocking(False)
    return s


def _checksum(data: bytes) -> int:
    if len(data) & 1:
        data += b"\x00"
    s = 0
    for i in range(0, len(data), 2):
        s += (data[i] << 8) | data[i + 1]
    s = (s >> 16) + (s & 0xFFFF)
    s += s >> 16
    return ~s & 0xFFFF


def build_ip_udp_packet(src_ip: str, dst_ip: str, src_port: int, dst_port: int, payload: bytes) -> bytes:
    src_ip_bytes = socket.inet_aton(src_ip)
    dst_ip_bytes = socket.inet_aton(dst_ip)

    udp_len = 8 + len(payload)
    total_len = 20 + udp_len

    # IP header (20 bytes, no options)
    ip_id = random.randint(0, 65535)
    ip_header = struct.pack(
        "!BBHHHBBH4s4s",
        0x45,           # version + IHL
        0x00,           # TOS
        total_len,      # total length
        ip_id,          # identification
        0x4000,         # flags (DF) + fragment offset
        64,             # TTL
        17,             # protocol (UDP)
        0,              # checksum (placeholder)
        src_ip_bytes,
        dst_ip_bytes,
    )
    ip_csum = _checksum(ip_header)
    ip_header = ip_header[:10] + struct.pack("!H", ip_csum) + ip_header[12:]

    # UDP header
    udp_header = struct.pack("!HHHH", src_port, dst_port, udp_len, 0)

    # UDP checksum (pseudo-header + udp header + payload)
    pseudo = src_ip_bytes + dst_ip_bytes + struct.pack("!BBH", 0, 17, udp_len)
    udp_csum = _checksum(pseudo + udp_header + payload)
    if udp_csum == 0:
        udp_csum = 0xFFFF
    udp_header = udp_header[:6] + struct.pack("!H", udp_csum)

    return ip_header + udp_header + payload
