import argparse, os, socket, ssl, sys, threading, time, urllib.request, zlib

parser = argparse.ArgumentParser(description="Forward Hamachi peers to the SPT server on the 7900XTX.")
parser.add_argument("--listen-ip", default="25.32.24.81")
parser.add_argument("--dest-ip", default="192.168.0.12")
parser.add_argument("--tcp-port", type=int, default=6969, help="SPT server port. 0 skips TCP.")
parser.add_argument("--extra-tcp-port", type=int, action="append", default=[],
                    help="Another TCP port to forward to the same port on the server, e.g. 6970 for the profile page. Repeatable.")
parser.add_argument("--udp-port", type=int, default=0,
                    help="Fika raid port to forward, 25565 for the headless. 0 (default) leaves UDP on this PC.")
parser.add_argument("--udp-dest-port", type=int, default=0, help="Server-side UDP port. Defaults to --udp-port.")
parser.add_argument("--udp-idle", type=float, default=120.0, help="Seconds before an idle UDP peer is dropped.")
parser.add_argument("--check-headless", action="store_true",
                    help="Print the server's /fika/headless/available and exit.")
args = parser.parse_args()
LISTEN_IP = args.listen_ip
DEST_IP = args.dest_ip
BUF = 4 << 20


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def tcp_forward(listen_port, dest_port):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((LISTEN_IP, listen_port))
    srv.listen(32)
    log(f"tcp {LISTEN_IP}:{listen_port} -> {DEST_IP}:{dest_port}")
    def pipe(a, b):
        try:
            while True:
                data = a.recv(65536)
                if not data:
                    break
                b.sendall(data)
        except OSError:
            pass
        finally:
            try: a.shutdown(socket.SHUT_RDWR)
            except OSError: pass
            try: b.shutdown(socket.SHUT_RDWR)
            except OSError: pass
    while True:
        client, addr = srv.accept()
        remote = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            remote.connect((DEST_IP, dest_port))
        except OSError as e:
            log(f"tcp connect failed {addr}: {e}")
            client.close()
            continue
        log(f"tcp {addr[0]}:{addr[1]}")
        threading.Thread(target=pipe, args=(client, remote), daemon=True).start()
        threading.Thread(target=pipe, args=(remote, client), daemon=True).start()


def udp_socket():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, BUF)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, BUF)
    return s


def udp_forward(listen_port, dest_port, idle):
    sock = udp_socket()
    try:
        sock.bind((LISTEN_IP, listen_port))
    except OSError as e:
        raise OSError(f"cannot bind UDP {LISTEN_IP}:{listen_port} ({e}). "
                      "If EFT on this PC is hosting a raid, it owns this port.") from e
    log(f"udp {LISTEN_IP}:{listen_port} -> {DEST_IP}:{dest_port}")
    # One upstream socket per Hamachi peer, so the headless sees each player as its own endpoint.
    peers = {}  # (ip, port) -> [upstream socket, last activity]
    lock = threading.Lock()

    def pump(addr, remote):
        while True:
            try:
                data = remote.recv(65535)
            except socket.timeout:
                with lock:
                    entry = peers.get(addr)
                    if entry is not None and time.monotonic() - entry[1] <= idle:
                        continue
                    peers.pop(addr, None)
                break
            except ConnectionResetError:
                # Windows turns ICMP port-unreachable into this, e.g. before the headless opens
                # its raid port. The socket still works, so keep the peer.
                continue
            except OSError:
                with lock:
                    peers.pop(addr, None)
                break
            with lock:
                entry = peers.get(addr)
                if entry is not None:
                    entry[1] = time.monotonic()
            try:
                sock.sendto(data, addr)
            except OSError:
                pass
        remote.close()
        log(f"udp {addr[0]}:{addr[1]} idle, dropped")

    while True:
        try:
            data, addr = sock.recvfrom(65535)
        except ConnectionResetError:
            # ICMP from a peer that already left (Windows). Not fatal.
            continue
        now = time.monotonic()
        with lock:
            entry = peers.get(addr)
            if entry is None:
                remote = udp_socket()
                remote.settimeout(5)
                remote.connect((DEST_IP, dest_port))
                entry = [remote, now]
                peers[addr] = entry
                threading.Thread(target=pump, args=(addr, remote), daemon=True).start()
                log(f"udp {addr[0]}:{addr[1]} new peer")
            entry[1] = now
            remote = entry[0]
        try:
            remote.send(data)
        except OSError:
            pass


def check_headless():
    url = f"https://{DEST_IP}:{args.tcp_port or 6969}/fika/headless/available"
    try:
        data = urllib.request.urlopen(url, context=ssl._create_unverified_context(), timeout=5).read()
    except OSError as e:
        print(f"cannot reach {url}: {e}")
        return 2
    try:
        data = zlib.decompress(data)
    except zlib.error:
        pass
    text = data.decode("utf-8", "replace")
    print(text)
    return 0 if "headlessSessionID" in text else 1


def run(fn, *a):
    try:
        fn(*a)
    except BaseException as e:
        log(f"{fn.__name__} stopped: {e}")
        os._exit(1)


if __name__ == "__main__":
    if args.check_headless:
        sys.exit(check_headless())
    tcp_ports = [p for p in dict.fromkeys([args.tcp_port, *args.extra_tcp_port]) if p]
    if not tcp_ports and not args.udp_port:
        parser.error("nothing to forward")
    # Without --udp-port, raid UDP stays on this PC so EFT here can host.
    # Forwarding it makes a local host fail with AddressAlreadyInUse.
    if args.udp_port:
        threading.Thread(target=run, daemon=True,
                         args=(udp_forward, args.udp_port, args.udp_dest_port or args.udp_port, args.udp_idle)).start()
    for port in tcp_ports:
        threading.Thread(target=run, args=(tcp_forward, port, port), daemon=True).start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
