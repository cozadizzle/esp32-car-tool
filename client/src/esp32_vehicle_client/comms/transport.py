"""
Connection / Transport Layer (MVP serial primary).

Transport base + SerialTransport.
- Non-blocking reads via background thread + queue (pyserial is sync).
- write_line for menu choices / commands.
- exec_repl for basic python execution (requires device at >>> prompt).
- Auto line reading with callback or iterator.

Future: WebREPLTransport.
"""
from __future__ import annotations
import asyncio
import queue
import threading
import time
from abc import ABC, abstractmethod
from typing import Optional, Callable, AsyncIterator

try:
    import serial
except ImportError:
    serial = None  # type: ignore


class Transport(ABC):
    @abstractmethod
    async def open(self) -> None: ...
    @abstractmethod
    async def close(self) -> None: ...
    @abstractmethod
    async def write_line(self, line: str) -> None: ...
    @abstractmethod
    async def read_lines(self) -> AsyncIterator[str]: ...
    @abstractmethod
    async def exec_repl(self, cmd: str, timeout: float = 5.0, capture_output: bool = True) -> str: ...
    @property
    @abstractmethod
    def is_open(self) -> bool: ...


class SerialTransport(Transport):
    """
    Primary transport for USB CDC serial to ESP32-S2.
    Robust to ANSI, menu prompts, listen floods.
    Uses a reader thread pumping into asyncio queue for non-blocking.
    """

    def __init__(self, port: str, baud: int = 115200, timeout: float = 0.1):
        if serial is None:
            raise RuntimeError("pyserial not installed. pip install pyserial")
        self.port = port
        self.baud = baud
        self.timeout = timeout
        self._ser: Optional[serial.Serial] = None
        self._reader_thread: Optional[threading.Thread] = None
        self._read_queue: queue.Queue[str] = queue.Queue(maxsize=10000)
        self._stop_event = threading.Event()
        self._lock = asyncio.Lock()  # for writes

    @property
    def is_open(self) -> bool:
        return self._ser is not None and self._ser.is_open

    async def open(self) -> None:
        if self.is_open:
            return
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._open_sync)
        self._stop_event.clear()
        self._reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
        self._reader_thread.start()
        # Small settle for device to be ready after open (Thonny-like)
        await asyncio.sleep(0.3)

    def _open_sync(self) -> None:
        self._ser = serial.Serial(
            port=self.port,
            baudrate=self.baud,
            timeout=self.timeout,
            write_timeout=1.0,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
        )
        # Flush any banner/garbage on connect
        self._ser.reset_input_buffer()
        self._ser.reset_output_buffer()

    def _reader_loop(self) -> None:
        assert self._ser is not None
        buf = b""
        while not self._stop_event.is_set():
            try:
                chunk = self._ser.read(256)
                if chunk:
                    buf += chunk
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        try:
                            s = line.decode("utf-8", errors="replace").rstrip("\r")
                            self._read_queue.put_nowait(s)
                        except Exception:
                            pass
                else:
                    time.sleep(0.005)
            except Exception:
                time.sleep(0.02)  # transient errors ok, keep thread alive

    async def close(self) -> None:
        self._stop_event.set()
        if self._reader_thread and self._reader_thread.is_alive():
            self._reader_thread.join(timeout=1.0)
        if self._ser:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None

    async def write_line(self, line: str) -> None:
        if not self.is_open or self._ser is None:
            raise RuntimeError("Serial not open")
        data = (line.rstrip("\r\n") + "\r\n").encode("utf-8")
        async with self._lock:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, lambda: self._ser.write(data))  # type: ignore
            await loop.run_in_executor(None, self._ser.flush)  # type: ignore

    async def read_lines(self) -> AsyncIterator[str]:
        """Async generator yielding lines as they arrive (non-blocking for UI)."""
        while True:
            try:
                line = self._read_queue.get_nowait()
                yield line
            except queue.Empty:
                await asyncio.sleep(0.005)
                if not self.is_open:
                    break

    async def exec_repl(self, cmd: str, timeout: float = 5.0, capture_output: bool = True) -> str:
        """
        Basic REPL exec (MVP).
        Assumes device is at Python >>> prompt (send '0' from menu to exit to REPL first).
        Sends the cmd (can be multi-line with ; or exec), waits for output until next prompt-ish.
        Very fragile; prefer high-level device facade methods for menu actions.
        """
        if not self.is_open:
            raise RuntimeError("Not connected")
        # Send the command
        await self.write_line(cmd)
        # Collect until we see something that looks like new prompt or timeout
        output_lines: list[str] = []
        start = asyncio.get_running_loop().time()
        prompt_seen = False
        async for line in self.read_lines():
            if capture_output:
                output_lines.append(line)
            clean = line.strip()
            if clean.startswith(">>>") or clean.startswith("..."):
                prompt_seen = True
            if (asyncio.get_running_loop().time() - start) > timeout:
                break
            if prompt_seen and len(output_lines) > 1:
                break
        return "\n".join(output_lines)

    async def send_menu_choice(self, choice: str) -> None:
        """Convenience: send a top-level menu number (or sub-response)."""
        await self.write_line(choice)

    async def drain_queue(self, max_lines: int = 200) -> list[str]:
        """Utility: pull pending lines without async iterator (for sync-ish contexts in MVP)."""
        lines: list[str] = []
        for _ in range(max_lines):
            try:
                lines.append(self._read_queue.get_nowait())
            except queue.Empty:
                break
        return lines


# --- WebREPLTransport (Phase 1 wireless support; matches device 2026-06 WiFi/WebREPL enhancements) ---
# Requires: pip install websocket-client (see pyproject [optional] webrepl)
# Device side: run webrepl_setup (password), menu 5 or 9, AUTO_CONNECT in wifi_config, ws://<ip>:8266/
# Integration: use for exec_python (Honda etc), menu drive via write_line (sends as repl input), status.
# Frame streaming: device listen prints should appear in ws output stream.
# Full webrepl binary protocol framing is advanced; this uses text mode + ws recv for lines.
try:
    import websocket  # from websocket-client
except ImportError:
    websocket = None  # type: ignore


class WebREPLTransport(Transport):
    """
    WebREPL transport for wireless ESP32 (no USB).
    Primary for exec_repl and command send (menu choices as input lines).
    Similar queue/thread reader pattern as Serial for TUI compat.
    """

    def __init__(self, host: str, port: int = 8266, password: str = "", timeout: float = 0.5):
        if websocket is None:
            raise RuntimeError("websocket-client not installed. pip install websocket-client (or [webrepl] extra)")
        self.host = host
        self.port = port
        self.password = password
        self.timeout = timeout
        self._ws: Optional[websocket.WebSocket] = None
        self._reader_thread: Optional[threading.Thread] = None
        self._read_queue: queue.Queue[str] = queue.Queue(maxsize=10000)
        self._stop_event = threading.Event()
        self._lock = asyncio.Lock()
        self._url = f"ws://{host}:{port}/"

    @property
    def is_open(self) -> bool:
        return self._ws is not None and self._ws.connected

    async def open(self) -> None:
        if self.is_open:
            return
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._open_sync)
        self._stop_event.clear()
        self._reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
        self._reader_thread.start()
        await asyncio.sleep(0.4)  # settle, password exchange in sync open

    def _open_sync(self) -> None:
        self._ws = websocket.create_connection(
            self._url,
            timeout=self.timeout,
            enable_multithread=True,
        )
        # WebREPL handshake: send password + \r\n if required
        if self.password:
            try:
                self._ws.send((self.password + "\r\n").encode("utf-8"))
            except Exception:
                pass
        # flush banner
        try:
            self._ws.settimeout(0.2)
            for _ in range(5):
                _ = self._ws.recv()
        except Exception:
            pass
        self._ws.settimeout(None)

    def _reader_loop(self) -> None:
        assert self._ws is not None
        while not self._stop_event.is_set():
            try:
                # recv may be bytes or str
                msg = self._ws.recv()
                if isinstance(msg, (bytes, bytearray)):
                    try:
                        s = msg.decode("utf-8", errors="replace").rstrip("\r\n")
                    except Exception:
                        s = str(msg)
                else:
                    s = str(msg).rstrip("\r\n")
                if s:
                    self._read_queue.put_nowait(s)
            except Exception:
                time.sleep(0.02)

    async def close(self) -> None:
        self._stop_event.set()
        if self._reader_thread and self._reader_thread.is_alive():
            self._reader_thread.join(timeout=1.0)
        if self._ws:
            try:
                self._ws.close()
            except Exception:
                pass
            self._ws = None

    async def write_line(self, line: str) -> None:
        if not self.is_open or self._ws is None:
            raise RuntimeError("WebREPL not open")
        data = (line.rstrip("\r\n") + "\r\n").encode("utf-8")
        async with self._lock:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, lambda: self._ws.send(data))  # type: ignore

    async def read_lines(self) -> AsyncIterator[str]:
        while True:
            try:
                line = self._read_queue.get_nowait()
                yield line
            except queue.Empty:
                await asyncio.sleep(0.005)
                if not self.is_open:
                    break

    async def exec_repl(self, cmd: str, timeout: float = 5.0, capture_output: bool = True) -> str:
        """REPL exec over WebREPL (primary strength for Honda etc without serial)."""
        if not self.is_open:
            raise RuntimeError("Not connected via WebREPL")
        await self.write_line(cmd)
        output_lines: list[str] = []
        start = asyncio.get_running_loop().time()
        prompt_seen = False
        async for line in self.read_lines():
            if capture_output:
                output_lines.append(line)
            clean = line.strip()
            if clean.startswith(">>>") or clean.startswith("..."):
                prompt_seen = True
            if (asyncio.get_running_loop().time() - start) > timeout:
                break
            if prompt_seen and len(output_lines) > 1:
                break
        return "\n".join(output_lines)

    async def send_menu_choice(self, choice: str) -> None:
        # Over webrepl, menu choices are just input lines (device reads from stdin/uart equiv)
        await self.write_line(choice)

    async def drain_queue(self, max_lines: int = 200) -> list[str]:
        lines: list[str] = []
        for _ in range(max_lines):
            try:
                lines.append(self._read_queue.get_nowait())
            except queue.Empty:
                break
        return lines
