import asyncio
import socket

from data_cap import parse_spoofed_packet


def create_v4_udp_dgram_socket(blocking: bool, bind_addr: tuple) -> socket.socket:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setblocking(blocking)
    s.bind(bind_addr)
    return s


async def spoofed_recv_loop(
    listen_ip: str,
    listen_port: int,
    h_inbound_socket: socket.socket,
    h_inbound_bind_addr: tuple,
    last_h_addr_ref: list,  # mutable ref: [addr | None]
    chksum_pass: bytes,
    create_socket_func,
):
    loop = asyncio.get_running_loop()
    bind_addr = (listen_ip, listen_port)
    recv_socket = create_v4_udp_dgram_socket(False, bind_addr)
    print(f"spoofed_receiver listening on {listen_ip}:{listen_port}")

    while True:
        try:
            raw_data, addr = await loop.sock_recvfrom(recv_socket, 65575)
        except Exception as e:
            print("spoofed_receiver recv error:", e)
            recv_socket.close()
            while True:
                try:
                    recv_socket = create_v4_udp_dgram_socket(False, bind_addr)
                except Exception as e2:
                    print("spoofed_receiver socket create error:", e2)
                    await asyncio.sleep(1)
                    continue
                break
            continue

        if not raw_data:
            continue

        result = parse_spoofed_packet(raw_data, chksum_pass)
        if result is None:
            continue

        seq, payload = result

        if last_h_addr_ref[0] is None:
            continue

        use_h_inbound_socket = h_inbound_socket
        try:
            await loop.sock_sendto(use_h_inbound_socket, payload, last_h_addr_ref[0])
        except Exception as e:
            print("spoofed_receiver h_inbound send error:", e)
            use_h_inbound_socket.close()
            while True:
                if h_inbound_socket != use_h_inbound_socket:
                    break
                try:
                    h_inbound_socket = create_socket_func(False, h_inbound_bind_addr)
                except Exception as e2:
                    print("spoofed_receiver h_inbound create error:", e2)
                    await asyncio.sleep(1)
                    continue
                break
