import asyncio
import random
import socket
import sys

from data_cap import build_spoofed_packet
from ip_rotation import IPRotator


async def spoofed_send_loop(
    h_inbound_socket: socket.socket,
    h_inbound_bind_addr: tuple,
    use_fixed_h_addr: bool,
    last_h_addr_ref: list,  # mutable ref: [addr | None]
    chksum_pass: bytes,
    ip_rotator: IPRotator,
    client_ip: str,
    client_port: int,
    send_interval: float,
    create_socket_func,
    test_mode: bool = False,
):
    loop = asyncio.get_running_loop()
    seq = random.randint(0, 0xFFFFFFFF)

    if test_mode:
        # Test mode: use regular UDP socket (no spoofing, works on all platforms)
        send_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        send_sock.setblocking(False)
        raw_sock = None
        build_ip_udp_packet = None
        print("spoofed_sender: TEST MODE (no IP spoofing, using regular UDP)")
    else:
        from utility.raw_socket import create_raw_socket, build_ip_udp_packet as _build
        build_ip_udp_packet = _build
        raw_sock = create_raw_socket()
        send_sock = None

    while True:
        use_h_inbound_socket = h_inbound_socket
        try:
            raw_data, addr_h = await loop.sock_recvfrom(use_h_inbound_socket, 65575)
            if not addr_h:
                raise ValueError("h inbound socket no addr!")
        except Exception as e:
            print("spoofed_sender h_inbound_socket recv error:", e)
            use_h_inbound_socket.close()
            while True:
                if h_inbound_socket != use_h_inbound_socket:
                    break
                try:
                    h_inbound_socket = create_socket_func(False, h_inbound_bind_addr)
                except Exception as e2:
                    print("spoofed_sender h_inbound_socket create error:", e2)
                    await asyncio.sleep(1)
                    continue
                break
            continue

        if use_fixed_h_addr:
            if addr_h != last_h_addr_ref[0]:
                continue
        elif last_h_addr_ref[0] != addr_h:
            last_h_addr_ref[0] = addr_h
            print("spoofed_sender: received data from:", addr_h)

        if not raw_data:
            continue

        packet = build_spoofed_packet(raw_data, seq, chksum_pass)
        seq = (seq + 1) & 0xFFFFFFFF

        src_ip = ip_rotator.next_ip()

        try:
            if test_mode:
                await loop.sock_sendto(send_sock, packet, (client_ip, client_port))
            else:
                src_port = random.randint(1024, 65535)
                ip_packet = build_ip_udp_packet(src_ip, client_ip, src_port, client_port, packet)
                raw_sock.sendto(ip_packet, (client_ip, 0))
        except Exception as e:
            print("spoofed_sender send error:", e)

        if send_interval > 0:
            await asyncio.sleep(send_interval)
