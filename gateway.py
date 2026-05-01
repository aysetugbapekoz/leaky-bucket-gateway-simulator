import argparse
import socket
import threading
import queue
import time
import logging
from collections import deque

import matplotlib.pyplot as plt
import matplotlib.animation as animation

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

SERVER_HOST = "127.0.0.1"
SERVER_PORT = 6000

RECV_BUFFER = 4096
HISTORY = 60                # seconds of history shown on graph


# ---------------------------------------------------------------------------
# Stats collector
# ---------------------------------------------------------------------------
class Stats:
    """Thread-safe per-second counters fed into rolling deques for plotting."""

    def __init__(self, history: int = HISTORY):
        self._lock = threading.Lock()
        self._accepted_total = 0
        self._dropped_total = 0
        self._prev_accepted = 0
        self._prev_dropped = 0

        self.accepted_hist: deque = deque([0] * history, maxlen=history)
        self.dropped_hist:  deque = deque([0] * history, maxlen=history)
        self.queue_hist:    deque = deque([0] * history, maxlen=history)

    def inc_accepted(self):
        with self._lock:
            self._accepted_total += 1

    def inc_dropped(self):
        with self._lock:
            self._dropped_total += 1

    def tick(self, queue_size: int):
        """Called every second — records per-second deltas into deques."""
        with self._lock:
            acc = self._accepted_total - self._prev_accepted
            drp = self._dropped_total - self._prev_dropped
            self._prev_accepted = self._accepted_total
            self._prev_dropped  = self._dropped_total
            self.accepted_hist.append(acc)
            self.dropped_hist.append(drp)
            self.queue_hist.append(queue_size)

    def snapshot(self) -> tuple[list, list, list]:
        """Returns thread-safe copies of the three series."""
        with self._lock:
            return (
                list(self.accepted_hist),
                list(self.dropped_hist),
                list(self.queue_hist),
            )


# ---------------------------------------------------------------------------
# Leaky Bucket
# ---------------------------------------------------------------------------
class LeakyBucket:
    """Fixed-capacity queue that drains at a constant leak rate."""

    def __init__(self, capacity: int, leak_rate: float, stats: Stats):
        self.capacity  = capacity
        self.leak_rate = leak_rate
        self._queue    = queue.Queue(maxsize=capacity)
        self._stats    = stats

    def enqueue(self, packet: bytes, client_id: str) -> bool:
        try:
            self._queue.put_nowait(packet)
            self._stats.inc_accepted()
            logging.info(f"[BUCKET] Enqueued from {client_id} | queue={self._queue.qsize()}/{self.capacity}")
            return True
        except queue.Full:
            self._stats.inc_dropped()
            logging.warning(f"[BUCKET] DROP from {client_id} | bucket full ({self.capacity})")
            return False

    def start_leaking(self, server_sock: socket.socket):
        """Background thread — drains queue at a constant rate toward server."""
        interval = 1.0 / self.leak_rate
        while True:
            try:
                packet = self._queue.get(timeout=1.0)
                try:
                    server_sock.sendall(packet)
                    logging.info("[LEAK]   Forwarded packet to server")
                except OSError as e:
                    logging.error(f"[LEAK]   Server send error: {e}")
                    break
            except queue.Empty:
                pass
            time.sleep(interval)

    @property
    def queue_size(self) -> int:
        return self._queue.qsize()


# ---------------------------------------------------------------------------
# Stats ticker (1 s background thread)
# ---------------------------------------------------------------------------
def run_stats_ticker(stats: Stats, bucket: LeakyBucket):
    while True:
        time.sleep(1.0)
        stats.tick(bucket.queue_size)


# ---------------------------------------------------------------------------
# Client handler (one thread per connected client)
# ---------------------------------------------------------------------------
def handle_client(conn: socket.socket, addr: tuple, bucket: LeakyBucket):
    client_id = f"{addr[0]}:{addr[1]}"
    logging.info(f"[GATEWAY] Client connected: {client_id}")
    try:
        while True:
            data = conn.recv(RECV_BUFFER)
            if not data:
                break
            accepted = bucket.enqueue(data, client_id)
            conn.sendall(b"200 OK\n" if accepted else b"429 Rejected\n")
    except OSError as e:
        logging.error(f"[GATEWAY] {client_id} error: {e}")
    finally:
        conn.close()
        logging.info(f"[GATEWAY] {client_id} disconnected")


# ---------------------------------------------------------------------------
# Accept loop (background thread — keeps main thread free for matplotlib)
# ---------------------------------------------------------------------------
def run_accept_loop(bucket: LeakyBucket):
    listen_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listen_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listen_sock.bind((GATEWAY_HOST, GATEWAY_PORT))
    listen_sock.listen()
    logging.info(f"[GATEWAY] Listening on {GATEWAY_HOST}:{GATEWAY_PORT}")
    try:
        while True:
            conn, addr = listen_sock.accept()
            threading.Thread(
                target=handle_client, args=(conn, addr, bucket), daemon=True
            ).start()
    except OSError:
        pass
    finally:
        listen_sock.close()


# ---------------------------------------------------------------------------
# Real-time visualizer  (runs on main thread — matplotlib requirement)
# ---------------------------------------------------------------------------
def run_visualizer(stats: Stats, capacity: int, rate: float):
    x = list(range(HISTORY))

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7), facecolor="#1e1e2e")
    fig.suptitle("Gateway — Leaky Bucket Monitor", fontsize=14,
                 fontweight="bold", color="white")

    for ax in (ax1, ax2):
        ax.set_facecolor("#2a2a3e")
        ax.tick_params(colors="white")
        ax.xaxis.label.set_color("white")
        ax.yaxis.label.set_color("white")
        ax.title.set_color("white")
        for spine in ax.spines.values():
            spine.set_edgecolor("#555577")
        ax.grid(True, alpha=0.2, color="white")

    # --- subplot 1 : Accepted vs Dropped ---
    line_acc, = ax1.plot(x, [0] * HISTORY, color="#4caf50", linewidth=2,
                         label="Accepted")
    line_drp, = ax1.plot(x, [0] * HISTORY, color="#f44336", linewidth=2,
                         label="Dropped")
    ax1.set_xlim(0, HISTORY - 1)
    ax1.set_ylim(0, rate * 2)
    ax1.set_ylabel("Packets / sec")
    ax1.set_title("Accepted vs Dropped (per second)")
    ax1.legend(facecolor="#2a2a3e", labelcolor="white", loc="upper left")

    # --- subplot 2 : Bucket occupancy ---
    line_q, = ax2.plot(x, [0] * HISTORY, color="#42a5f5", linewidth=2,
                       label="Queue size")
    ax2.axhline(y=capacity, color="#ff9800", linestyle="--",
                linewidth=1.5, label=f"Capacity ({capacity})")
    ax2.set_xlim(0, HISTORY - 1)
    ax2.set_ylim(0, capacity + 5)
    ax2.set_ylabel("Packets in queue")
    ax2.set_xlabel(f"Last {HISTORY} seconds")
    ax2.set_title("Bucket Occupancy")
    ax2.legend(facecolor="#2a2a3e", labelcolor="white", loc="upper left")

    plt.tight_layout()

    def update(_frame):
        acc, drp, q = stats.snapshot()

        line_acc.set_ydata(acc)
        line_drp.set_ydata(drp)
        line_q.set_ydata(q)

        # Auto-scale top chart
        peak = max(max(acc, default=0), max(drp, default=0), rate)
        ax1.set_ylim(0, peak * 1.4 + 1)

        # Redraw fill under queue line (remove old collections first)
        for col in list(ax2.collections):
            col.remove()
        ax2.fill_between(x, 0, q, alpha=0.25, color="#42a5f5")

        return line_acc, line_drp, line_q

    ani = animation.FuncAnimation(   # noqa: F841  (keep reference alive)
        fig, update, interval=500, blit=False, cache_frame_data=False
    )
    plt.show()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Leaky Bucket Gateway")
    parser.add_argument(
        "--capacity", type=int, default=20,
        help="Max packets the bucket queue can hold (default: 20)",
    )
    parser.add_argument(
        "--rate", type=float, default=5.0,
        help="Packets forwarded to server per second (default: 5.0)",
    )
    args = parser.parse_args()

    # Connect to server first
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.connect((SERVER_HOST, SERVER_PORT))
    logging.info(f"[GATEWAY] Connected to server at {SERVER_HOST}:{SERVER_PORT}")
    logging.info(
        f"[GATEWAY] Starting with capacity={args.capacity} pkts, "
        f"leak_rate={args.rate} pkt/s"
    )

    stats  = Stats()
    bucket = LeakyBucket(args.capacity, args.rate, stats)

    # Background threads
    threading.Thread(target=bucket.start_leaking, args=(server_sock,), daemon=True).start()
    threading.Thread(target=run_stats_ticker,     args=(stats, bucket),  daemon=True).start()
    threading.Thread(target=run_accept_loop,      args=(bucket,),        daemon=True).start()

    # Matplotlib lives on the main thread
    run_visualizer(stats, args.capacity, args.rate)

    logging.info("[GATEWAY] Window closed — shutting down.")
    server_sock.close()


if __name__ == "__main__":
    main()
