# QQ-Tunnel-App — LLM Context Document

## What This Project Is

QQ is a **bidirectional UDP tunnel over DNS**. It encodes arbitrary UDP data (e.g., WireGuard, Hysteria 2) into DNS queries and sends them through public DNS resolvers to bypass network restrictions. Both sides run the same Python codebase with swapped configs.

**We recently added a spoofed UDP downlink** — the server can send return traffic as raw UDP packets with forged source IPs directly to the client, bypassing DNS for the downlink. This dramatically improves downlink throughput (no base32 encoding overhead).

## Architecture

```
ORIGINAL (both directions via DNS):
  Client ──DNS query──> Resolver ──> Server :53
  Client <──DNS query── Resolver <── Server

NEW HYBRID (uplink DNS, downlink spoofed):
  Client ──DNS query──> Resolver ──> Server :53       (unchanged)
  Client :19523 <──raw UDP (spoofed src IP)── Server   (NEW)
```

### Full Stack with Hysteria 2

```
[User Apps] -> [SOCKS5 :1080 / HTTP :8080] -> [Hysteria2 Client]
                                                     |
                                                UDP to 127.0.0.1:10443
                                                     |
                                              [QQ Client h_inbound :10443]
                                                     |
                                            DNS uplink / Spoofed downlink
                                                     |
                                              [QQ Server :53 + :10443]
                                                     |
                                                UDP to 127.0.0.1:4443
                                                     |
                                              [Hysteria2 Server :4443] -> Internet
```

## File Map

### Core DNS Tunnel (original)
- **`main.py`** — Entry point. Async event loop. `h_recv()` encodes local UDP→DNS and sends via resolvers. `wan_recv()` receives DNS queries, decodes, delivers to local UDP. `main()` conditionally starts spoofed sender/receiver based on config.
- **`data_cap.py`** — Data encoding/framing. `get_base32_final_domains()` encodes data into DNS domain labels. `get_chunk_data()` decodes. Also contains spoofed packet framing: `build_spoofed_packet()` and `parse_spoofed_packet()`.
- **`data_handler.py`** — Fragment reassembly. `DataHandler.new_data_event()` collects fragments by `data_offset` and reassembles when complete. Only used by DNS path (spoofed path doesn't fragment).
- **`utility/dns.py`** — DNS packet construction/parsing. `build_dns_query()`, `handle_dns_request()`, `create_noerror_empty_response()`.
- **`utility/base32.py`** — Base32 encoding without padding for DNS label encoding.
- **`config.json`** — Runtime configuration (see Config section below).

### Spoofed Downlink (new, MVP)
- **`spoofed_sender.py`** — Server-side async loop. Reads from `h_inbound_socket`, wraps in QQTN framing, sends via raw socket with spoofed source IP to client. Has `test_mode=True` option that uses regular UDP instead of raw sockets (for Windows/testing).
- **`spoofed_receiver.py`** — Client-side async loop. Listens on UDP port for spoofed packets, validates magic+CRC32, forwards payload to local app (WireGuard/Hysteria).
- **`ip_rotation.py`** — `IPRotator` class. Loads IPs from file, provides `next_ip()` with strategies: `per_packet` (round-robin), `time_based` (rotate every N seconds), `random`.
- **`utility/raw_socket.py`** — Raw socket with `IP_HDRINCL`. `build_ip_udp_packet()` crafts IP+UDP headers with spoofed source. Linux-only (raises error on Windows).
- **`spoof_ips.txt`** — Template for spoofable source IPs (one per line, `//` comments).

### Hysteria 2 Integration
- **`hysteria/server.yaml`** — Hysteria 2 server config, listens on `127.0.0.1:4443`.
- **`hysteria/client.yaml`** — Hysteria 2 client config, connects to `127.0.0.1:10443`, exposes SOCKS5 `:1080` and HTTP `:8080`.
- **`hysteria/qq_server_config.json`** — Example QQ config for server side (spoofed_downlink enabled).
- **`hysteria/qq_client_config.json`** — Example QQ config for client side (spoofed_listen enabled).
- **`hysteria/generate_cert.py`** — Generates self-signed TLS cert for Hysteria 2. Requires `pip install cryptography`.
- **`hysteria/download.py`** — Downloads Hysteria 2 binary for current platform from GitHub releases.
- **`hysteria/hysteria.exe`** — Downloaded binary (v2.6.1, not in git).
- **`hysteria/cert.pem`** / **`hysteria/key.pem`** — Generated TLS cert (not in git).

### Testing
- **`test_spoofed.py`** — End-to-end local test for spoofed pipeline. Runs echo_server→spoofed_sender→spoofed_receiver→test_client. All on localhost with test_mode (no raw sockets). **Last run: 5/5 packets passed.**

### Other
- **`dns_Out2Iran.txt`** — List of DNS resolvers with their max_domain_length. Format: `IP // comment`.

## Config Schema (`config.json`)

```json
{
  // --- Original DNS tunnel fields ---
  "dns_ips": [],                    // DNS resolver IPs for uplink (round-robin)
  "send_interface_ip": "",          // Source IP for outbound DNS queries
  "receive_interface_ip": "",       // IP to bind DNS listener
  "receive_port": 53,               // DNS listen port
  "send_domain": "",                // Domain for outbound DNS queries (needs NS delegation)
  "recv_domain": "",                // Domain expected in inbound DNS queries
  "h_in_address": "127.0.0.1:10443", // Local UDP endpoint (connects to WireGuard/Hysteria)
  "h_out_address": "",              // Fixed remote UDP endpoint (empty = auto-discover)
  "max_domain_len": 99,            // Max DNS domain length (some resolvers support 253)
  "max_sub_len": 63,               // Max DNS label length
  "retries": 1,                    // Retry count (sends retries+1 copies, each to next resolver)
  "send_query_type_int": 1,        // DNS query type (1=A, 28=AAAA)
  "recv_query_type_int": 1,        // Expected inbound query type
  "chksum_pass": "",                // Shared secret for CRC32 authentication
  "packets_send_interval": 0.001,  // Delay between DNS query sends (seconds)
  "send_sock_numbers": 8192,       // Number of UDP sockets (bypasses resolver rate-limiting)

  // --- Spoofed downlink (server enables this) ---
  "spoofed_downlink": {
    "enabled": false,               // Master switch
    "spoof_ips_file": "spoof_ips.txt", // File with spoofable source IPs
    "rotation_strategy": "per_packet", // "per_packet" | "time_based" | "random"
    "rotation_interval_seconds": 60,   // For time_based strategy
    "client_ip": "",                // Client's public IP (must be directly reachable)
    "client_port": 19523,           // Port client listens on
    "send_interval": 0.0,          // Delay between spoofed sends (0 = no delay)
    "test_mode": false              // Use regular UDP instead of raw sockets
  },

  // --- Spoofed listener (client enables this) ---
  "spoofed_listen": {
    "enabled": false,               // Master switch
    "listen_ip": "0.0.0.0",        // Bind address
    "listen_port": 19523            // Must match server's client_port
  }
}
```

## Spoofed Packet Format (QQTN)

14-byte header prepended to raw payload (no DNS encoding, no fragmentation):

```
Offset  Size   Field
0       4      Magic: 0x51 0x51 0x54 0x4E ("QQTN")
4       1      Version: 0x01
5       1      Flags: 0x00 (reserved)
6       4      Sequence number (uint32 big-endian, wrapping)
10      4      CRC32 of (payload + chksum_pass)
14      N      Payload (raw app data)
```

## Key Data Flows

### DNS Uplink (h_recv → wan_send_from_queue)
1. `h_recv()` reads UDP from `h_inbound_socket` (WireGuard/Hysteria)
2. `get_base32_final_domains()` encodes data + CRC32 → base32 → DNS domain labels
3. Fragments if payload > chunk_len (up to 64 fragments per packet)
4. Builds DNS queries, pushes to per-resolver queues
5. `wan_send_from_queue()` sends queries to DNS resolvers with rate limiting

### DNS Downlink (wan_recv)
1. `wan_recv()` listens on port 53 for incoming DNS queries
2. Parses QNAME, validates domain matches `recv_domain`
3. `get_chunk_data()` extracts data_offset, fragment_part, payload
4. `DataHandler.new_data_event()` reassembles fragments
5. Complete packets: base32 decode → CRC32 validate → forward to `last_h_addr`

### Spoofed Downlink (spoofed_sender → spoofed_receiver)
1. `spoofed_send_loop()` reads UDP from `h_inbound_socket`
2. `build_spoofed_packet()` adds 14-byte QQTN header
3. `ip_rotator.next_ip()` selects spoofed source IP
4. `build_ip_udp_packet()` crafts raw IP+UDP packet (or regular UDP in test_mode)
5. Sends to `client_ip:client_port`
6. `spoofed_recv_loop()` receives, `parse_spoofed_packet()` validates, forwards to app

## How main.py Decides What to Run

```python
if spoofed_dl_enabled:
    # Server: run spoofed_send_loop INSTEAD of h_recv + DNS queues
    # (don't create 8192 send sockets either)
else:
    # Original: create DNS queues + run h_recv + wan_send_from_queue

wan_recv() always runs  # Handles inbound DNS queries

if spoofed_listen_enabled:
    # Client: additionally run spoofed_recv_loop
```

## Operational Requirements

- **Server (spoofed mode):** Linux + root/CAP_NET_RAW + network that allows IP spoofing (no BCP38)
- **Client (spoofed mode):** Firewall must allow inbound UDP on `listen_port` from any source
- **DNS tunnel:** Requires NS record delegation for `send_domain`/`recv_domain` to your server
- **Hysteria 2:** Requires TLS cert (self-signed OK with `insecure: true` on client)

## Roadmap

### Phase 1 — MVP (CURRENT, Python) ✅
- [x] Spoofed UDP downlink in QQ core
- [x] IP rotation from file (per-packet / time-based / random)
- [x] QQTN packet framing with CRC32 validation
- [x] Test mode for Windows/local testing
- [x] Hysteria 2 integration setup
- [x] End-to-end test passing (test_spoofed.py: 5/5)
- [ ] Real two-machine test with actual IP spoofing
- [ ] Resolver modes (broadcast, round-robin per-sequence) — deferred

### Phase 2 — Cross-Platform App + Modes (Rust rewrite)
- Rewrite QQ core in Rust (tokio, zero-cost packet processing)
- Cross-platform client app with load balancing
- Manual resolver list with periodic testing and multiplexing config
- Tunnel modes: Full DNS, Full Spoofing, Hybrid
- NAT traversal (STUN or custom endpoint discovery)
- Resolver modes: broadcast, round-robin, per-sequence distribution on retries

### Phase 3 — Production Readiness
- CLI management menu
- Optional MongoDB/API for IP list and config management
- Resolver scanning and auto-selection
- Deployment scripts, testing suite, documentation

## Language Strategy
- **Phase 1:** Python (fast iteration, adequate for DNS-bottlenecked throughput)
- **Phase 2+:** Rust (cross-platform binaries, 100k+ pps, no GC jitter, tokio async)

## Important Patterns in the Codebase

1. **Socket error recovery:** All socket operations follow a pattern: try, on error close socket, recreate in a loop with 1s sleep, continue.
2. **Shared mutable state:** `last_h_addr` is shared via `last_h_addr_ref = [addr]` (list as mutable ref) between main.py, spoofed_sender.py, and spoofed_receiver.py.
3. **Round-robin everywhere:** DNS resolvers, send sockets, data_offset — all use index + modulo cycling.
4. **No encryption:** Only base32 encoding + CRC32 with shared secret. Not cryptographically secure — relies on Hysteria 2/WireGuard for actual encryption.
5. **Backward compatible:** All spoofed features are off by default. Without the new config fields, behavior is identical to the original.

## Testing Locally

```bash
# Spoofed pipeline test (no raw sockets needed)
python test_spoofed.py

# Hysteria 2 server
cd hysteria && ./hysteria.exe server -c server.yaml

# Hysteria 2 client
cd hysteria && ./hysteria.exe client -c client.yaml
```

## Git Ignore Recommendations
```
hysteria/hysteria.exe
hysteria/hysteria
hysteria/cert.pem
hysteria/key.pem
__pycache__/
```
