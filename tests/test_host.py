import asyncio
import importlib.util
import pathlib
import threading

import cv2
import numpy as np

_path = pathlib.Path(__file__).resolve().parent.parent / "host" / "ArdBLE&ESP32_host.py"
_spec = importlib.util.spec_from_file_location("host", _path)
host = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(host)


def keys(*held):
    return lambda key: key in held


def test_keys_map_to_commands():
    assert host.read_command(keys()) == b"N"
    assert host.read_command(keys("w")) == b"W"
    assert host.read_command(keys("s")) == b"S"
    assert host.read_command(keys("w", "a")) == b"A"  # steering wins, as before
    assert host.read_command(keys("esc", "w")) is None


class FakeClient:
    def __init__(self, address):
        self.sent = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def write_gatt_char(self, uuid, data):
        assert uuid == host.COMMAND_CHAR_UUID
        self.sent.append(data)


async def test_ble_loop_sends_commands_and_stops_the_car_on_quit():
    presses = iter([keys("w"), keys("w"), keys("d"), keys("esc")])
    current = {}

    def is_pressed(key):
        return current["f"](key)

    clients = []

    def factory(address):
        clients.append(FakeClient(address))
        return clients[-1]

    stop = threading.Event()

    async def drive():
        for f in presses:
            current["f"] = f
            await asyncio.sleep(0.02)

    current["f"] = keys("w")
    await asyncio.gather(
        host.run_ble_client("AA:BB", stop, period=0.01, client_factory=factory, is_pressed=is_pressed),
        drive(),
    )
    sent = clients[0].sent
    assert sent[0] == b"W" and b"D" in sent
    assert sent[-1] == b"N"  # car left stopped
    assert stop.is_set()


def test_video_loop_reads_a_stream_without_a_window(tmp_path):
    path = str(tmp_path / "clip.avi")
    out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    for i in range(12):
        out.write(np.full((48, 64, 3), i * 10, np.uint8))
    out.release()
    stop = threading.Event()
    frames = host.process_video_stream(path, stop, max_retries=0, show=False)
    assert frames == 12
    assert stop.is_set()  # tells the car control to stop too


def test_video_loop_gives_up_on_a_dead_stream():
    stop = threading.Event()
    assert host.process_video_stream("/nonexistent/stream", stop, max_retries=2,
                                     retry_delay=0, show=False) == 0
    assert stop.is_set()
