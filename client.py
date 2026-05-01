import socket
import argparse
import time
import json
import logging

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
GATEWAY_HOST = "127.0.0.1"
GATEWAY_PORT = 5000
RECV_BUFFER = 1024
RESPONSE_TIMEOUT = 2.0      # seconds to wait for gateway ACK


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def build_packet(client_id: str, seq: int) -> bytes:
    payload = {
        "id": client_id,
        "seq": seq,
        "timestamp": time.strftime("%H:%M:%S"),
    }
    return json.dumps(payload).encode()


def parse_response(raw: bytes) -> tuple[bool, str]:
    """Returns (accepted: bool, status_line: str)."""
    text = raw.decode(errors="replace").strip()
    accepted = text.startswith("200")
    return accepted, text


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Gateway load-test client")
    parser.add_argument("--id",    default="Client1",  help="Client name (e.g. User1, Hacker1)")
    parser.add_argument("--rate",  type=float, default=5.0, help="Packets per second to send")
    parser.add_argument("--burst", type=int,   default=20,  help="Total packets to send, then stop")
    args = parser.parse_args()

    interval = 1.0 / args.rate

    sent = accepted = rejected = 0

    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((GATEWAY_HOST, GATEWAY_PORT))
        sock.settimeout(RESPONSE_TIMEOUT)
        logging.info(f"[{args.id}] Connected to gateway {GATEWAY_HOST}:{GATEWAY_PORT}")
        logging.info(f"[{args.id}] Sending {args.burst} packets at {args.rate} pkt/s")
        print("-" * 60)

        for seq in range(1, args.burst + 1):
            packet = build_packet(args.id, seq)
            sock.sendall(packet)
            sent += 1

            # Wait for gateway ACK
            try:
                raw = sock.recv(RECV_BUFFER)
                ok, status = parse_response(raw)
                if ok:
                    accepted += 1
                    logging.info(f"[{args.id}] Seq={seq:>3} → {status}")
                else:
                    rejected += 1
                    logging.warning(f"[{args.id}] Seq={seq:>3} → {status}  *** DROPPED ***")
            except socket.timeout:
                # Gateway sent no reply within timeout — treat as unknown
                logging.warning(f"[{args.id}] Seq={seq:>3} → NO RESPONSE (timeout)")
                rejected += 1

            time.sleep(interval)

    except ConnectionRefusedError:
        logging.error(f"[{args.id}] Could not connect to gateway — is gateway.py running?")
        return
    except OSError as e:
        logging.error(f"[{args.id}] Socket error: {e}")
    finally:
        try:
            sock.close()
        except Exception:
            pass

    # ---------------------------------------------------------------------------
    # Summary
    # ---------------------------------------------------------------------------
    print("-" * 60)
    print(f"  CLIENT SUMMARY — {args.id}")
    print(f"  Total sent     : {sent}")
    print(f"  Accepted (200) : {accepted}")
    print(f"  Rejected (429) : {rejected}")
    if sent > 0:
        drop_rate = rejected / sent * 100
        print(f"  Drop rate      : {drop_rate:.1f}%")
    print("-" * 60)


if __name__ == "__main__":
    main()
