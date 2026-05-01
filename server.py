import socket
import threading
import time
import logging

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 6000          # must match gateway.py SERVER_PORT

PROCESSING_DELAY = 0.1      # seconds — simulates real workload per packet
RECV_BUFFER = 4096


# ---------------------------------------------------------------------------
# Connection handler (one thread per gateway connection)
# ---------------------------------------------------------------------------
def handle_connection(conn: socket.socket, addr: tuple):
    source = f"{addr[0]}:{addr[1]}"
    logging.info(f"[SERVER] New connection from {source}")
    packet_count = 0

    try:
        while True:
            data = conn.recv(RECV_BUFFER)
            if not data:
                logging.info(f"[SERVER] Connection closed by {source}")
                break

            packet_count += 1
            preview = data[:80].decode(errors="replace").strip()
            logging.info(f"[SERVER] Packet #{packet_count} from {source} | {len(data)} bytes | \"{preview}\"")

            # Simulate processing workload
            time.sleep(PROCESSING_DELAY)

            logging.info(f"[SERVER] Packet #{packet_count} processed OK")

    except OSError as e:
        logging.error(f"[SERVER] Connection error from {source}: {e}")
    finally:
        conn.close()
        logging.info(f"[SERVER] Closed connection from {source} | total_packets={packet_count}")


# ---------------------------------------------------------------------------
# Server entry point
# ---------------------------------------------------------------------------
def main():
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((SERVER_HOST, SERVER_PORT))
    server_sock.listen()
    logging.info(f"[SERVER] Listening on {SERVER_HOST}:{SERVER_PORT}")

    try:
        while True:
            try:
                conn, addr = server_sock.accept()
                t = threading.Thread(target=handle_connection, args=(conn, addr), daemon=True)
                t.start()
            except OSError as e:
                logging.error(f"[SERVER] Accept error: {e}")
    except KeyboardInterrupt:
        logging.info("[SERVER] Shutting down.")
    finally:
        server_sock.close()


if __name__ == "__main__":
    main()
