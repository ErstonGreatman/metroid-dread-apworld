"""
A stand-in for Metroid Dread's exlaunch network mod, for testing the client
without the game (dev tool).

It speaks the same protocol on a local port: answers handshakes and Lua
execs, sends game-state/inventory/pickup reports every 2 s, "collects"
pickups #1 and #0 after 6 and 10 s, accepts item deliveries and confirms them
like the game does, and drops the client after 10 s without a keep-alive.

Usage (use a port other than 6969 so a running game is never touched):
    python tools/fake_dread.py 16969 60 [--fragment] [--quiet] [--uuid ID] [--freeze-after N] [--mute-handshake]
    python tools/MetroidDreadClient.py --game-port 16969 localhost:38281

    --quiet           only report when asked (RL.UpdateRDVClient / RL.GetGameStateAndSend), like the real
                      game between events, instead of every 2 s
    --uuid ID         the seed's layout UUID it reports (default fake-uuid)
    --freeze-after N  the first connection goes silent after N s but stays open: a game session that is gone
                      while the emulator keeps its socket (later connections are a fresh game)
    --mute-handshake  the first connection never answers the handshake (a dead listener)
"""
import asyncio
import re
import struct
import sys
import time

T0 = time.time()
PORT = int(sys.argv[1])
RUN_FOR = float(sys.argv[2])
FRAGMENT = "--fragment" in sys.argv   # send data a few bytes at a time, like a slow network
QUIET = "--quiet" in sys.argv


def _value(flag: str, default):
    return type(default)(sys.argv[sys.argv.index(flag) + 1]) if flag in sys.argv else default


UUID = _value("--uuid", "fake-uuid")
FREEZE_AFTER = _value("--freeze-after", 0.0)
MUTE_HANDSHAKE = "--mute-handshake" in sys.argv
connections = [0]


def log(msg: str) -> None:
    print(f"[fake-dread {time.time() - T0:6.1f}s] {msg}", flush=True)


class FragmentingWriter:
    """Buffers writes; drain() sends them whole, or in 3-byte pieces with --fragment."""

    def __init__(self, writer: asyncio.StreamWriter) -> None:
        self._writer = writer
        self._buffer = b""
        self._lock = asyncio.Lock()   # the game sends each packet whole; never interleave

    def write(self, data: bytes) -> None:
        self._buffer += data

    async def drain(self) -> None:
        async with self._lock:
            data, self._buffer = self._buffer, b""
            if not FRAGMENT:
                self._writer.write(data)
                await self._writer.drain()
                return
            for i in range(0, len(data), 3):
                self._writer.write(data[i:i + 3])
                await self._writer.drain()
                await asyncio.sleep(0.002)

    def is_closing(self) -> bool:
        return self._writer.is_closing()

    def close(self) -> None:
        self._writer.close()


async def handle(reader: asyncio.StreamReader, raw_writer: asyncio.StreamWriter) -> None:
    writer = FragmentingWriter(raw_writer)
    connections[0] += 1
    first = connections[0] == 1
    log("client connected" + (" (fragmenting)" if FRAGMENT else ""))
    state = {"req": 0, "received": 0, "collected": set(), "keep_alive": time.time(), "pending": False}
    connected_at = time.time()

    def send(ptype: int, payload: bytes) -> None:
        writer.write(bytes([ptype]) + struct.pack("<l", len(payload)) + payload)

    def bits(indices: set) -> bytes:
        out = bytearray(19)          # 149 pickups -> 19 bytes
        for i in indices:
            out[i // 8] |= 1 << (i % 8)
        return bytes(out)

    def frozen() -> bool:
        return first and (MUTE_HANDSHAKE or (FREEZE_AFTER and time.time() - connected_at > FREEZE_AFTER))

    def report() -> None:
        send(8, b"s010_cave;false;0")
        send(5, b'{"index": 0,"inventory":[0]}')
        send(6, b"locations:" + bits(state["collected"]))
        if not state["pending"]:
            send(7, str(state["received"]).encode())

    async def game_loop() -> None:
        # What RL.UpdateRDVClient sends; the real game does this on events, we do it every 2 s.
        while not writer.is_closing():
            await asyncio.sleep(2)
            if frozen():
                continue
            elapsed = time.time() - connected_at
            if elapsed > 6 and 1 not in state["collected"]:
                state["collected"].add(1)
                log("Samus picks up pickup #1")
            if elapsed > 10 and 0 not in state["collected"]:
                state["collected"].add(0)
                log("Samus picks up pickup #0")
            if not QUIET:
                report()
            await writer.drain()
            if time.time() - state["keep_alive"] > 10:
                log("no keep-alive for 10 s -> closing")
                writer.close()

    async def confirm_item() -> None:
        await asyncio.sleep(1.5)        # the popup, then RL.ConfirmPickup
        state["received"] += 1
        state["pending"] = False
        send(7, str(state["received"]).encode())
        await writer.drain()

    task = asyncio.create_task(game_loop())
    try:
        while True:
            ptype = (await reader.readexactly(1))[0]
            if frozen() or (first and MUTE_HANDSHAKE):
                if ptype == 1:
                    await reader.readexactly(1)
                elif ptype == 3:
                    await reader.readexactly(struct.unpack("<l", await reader.readexactly(4))[0])
                state["keep_alive"] = time.time()   # stays open: the emulator keeps the socket
                continue
            if ptype == 1:
                await reader.readexactly(1)
                writer.write(bytes([1, state["req"]]))
                state["req"] = (state["req"] + 1) % 256
            elif ptype == 3:
                length = struct.unpack("<l", await reader.readexactly(4))[0]
                code = (await reader.readexactly(length)).decode("utf-8")
                answer = f"1,4096,false,{UUID},2.1.0".encode() if "RL.Version" in code else b""
                if QUIET and ("RL.GetGameStateAndSend" in code or "RL.UpdateRDVClient" in code):
                    report()
                m = re.search(r"RL\.ReceivePickup\((.+),RandomizerPowerup,.*,(\d+),(\d+)\)$", code)
                if m:
                    index = int(m.group(2))
                    if index == state["received"] and not state["pending"]:
                        state["pending"] = True
                        log(f"RECEIVED ITEM #{index}: {m.group(1)}")
                        asyncio.create_task(confirm_item())
                elif code.strip() == "RL.KillPlayer()":
                    log("KILLED by DeathLink")
                writer.write(bytes([3, state["req"], 1]) + struct.pack("<l", len(answer))[:3] + answer)
                state["req"] = (state["req"] + 1) % 256
            elif ptype == 4:
                state["keep_alive"] = time.time()
            await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionError) as e:
        log(f"client gone: {type(e).__name__}")
    finally:
        task.cancel()


async def main() -> None:
    server = await asyncio.start_server(handle, "127.0.0.1", PORT)
    log(f"listening on {PORT}")
    await asyncio.sleep(RUN_FOR)
    server.close()


asyncio.run(main())
