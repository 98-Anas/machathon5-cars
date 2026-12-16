"""Drive a Machathon car over BLE from the keyboard while showing its ESP32-CAM stream.

Run with --help for options. Car control and the video window run together:
the BLE loop runs in a background thread and the video window stays on the
main thread, which OpenCV needs on macOS.
"""

import argparse
import asyncio
import threading
import time

import cv2
import keyboard
from bleak import BleakClient, BleakScanner

COMMAND_CHAR_UUID = "00001142-0000-1000-8000-00805f9b34fb"
COMMAND_LABELS = {b"W": "Forward", b"S": "Backward", b"A": "Left", b"D": "Right", b"N": "Neutral"}


def read_command(is_pressed=keyboard.is_pressed):
    """Return the command for the keys held now, or None to quit.

    Steering wins over throttle when both are held, as in the original host:
    the car takes one command at a time.
    """
    if is_pressed("esc"):
        return None
    for key in ("a", "d", "w", "s"):
        if is_pressed(key):
            return key.upper().encode()
    return b"N"  # neutral: stop and centre


async def run_ble_client(device_address, stop, period=0.1, client_factory=BleakClient,
                         is_pressed=keyboard.is_pressed):
    async with client_factory(device_address) as client:
        print(f"Connected to {device_address}")
        print("Control the car: \nW/S: Accelerate/Decelerate\nA/D: Turn Left/Right\nESC: Quit")
        last = None
        while not stop.is_set():
            command = read_command(is_pressed)
            if command is None:
                print("Quitting...")
                break
            # Send every tick so the car keeps getting commands, but only print changes.
            await client.write_gatt_char(COMMAND_CHAR_UUID, command)
            if command != last:
                print(COMMAND_LABELS[command])
                last = command
            await asyncio.sleep(period)
        # Leave the car stopped when the host quits.
        await client.write_gatt_char(COMMAND_CHAR_UUID, b"N")
    stop.set()


async def discover_device(target_device_name, timeout=10.0):
    devices = await BleakScanner.discover(timeout=timeout)
    for device in devices:
        if device.name and target_device_name.lower() in device.name.lower():
            print(f"Found target device: {device.name}, Address: {device.address}")
            return device.address
    return None


async def connect_and_control_rc_car(target_device_name, stop):
    try:
        device_address = await discover_device(target_device_name)
        if device_address:
            await run_ble_client(device_address, stop)
        else:
            print(f"Target device {target_device_name!r} not found.")
    finally:
        stop.set()


def process_frame(frame):
    # PLACE YOUR ALGORITHM HERE
    # This is where competitors implement their algorithms, for example lane
    # detection on `frame`. The demo shows the original frame.
    return frame


def process_video_stream(esp32_cam_url, stop, max_retries=5, retry_delay=1.0, show=True):
    """Show the stream until 'q', the car control quits, or the stream stays down."""
    cap = cv2.VideoCapture(esp32_cam_url)
    failures = 0
    frames = 0
    try:
        while not stop.is_set():
            ret, frame = cap.read()
            if not ret:
                failures += 1
                if failures > max_retries:
                    print("Failed to grab frame; giving up on the stream")
                    break
                print(f"Failed to grab frame, reconnecting ({failures}/{max_retries})")
                cap.release()
                time.sleep(retry_delay)
                cap = cv2.VideoCapture(esp32_cam_url)
                continue
            failures = 0
            frames += 1
            processed_frame = process_frame(frame)
            if show:
                cv2.imshow("Processed Frame", processed_frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):  # Press 'q' to quit
                    break
    finally:
        cap.release()
        if show:
            cv2.destroyAllWindows()
        stop.set()
    return frames


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--device", default="Car 3", help="BLE name of the car (default: Car 3)")
    parser.add_argument("--cam-url", default="http://your_esp32_cam_stream_url",
                        help="ESP32-CAM stream URL")
    parser.add_argument("--no-control", action="store_true", help="only show the video")
    parser.add_argument("--no-video", action="store_true", help="only drive the car")
    args = parser.parse_args(argv)

    stop = threading.Event()
    control = None
    if not args.no_control:
        control = threading.Thread(
            target=lambda: asyncio.run(connect_and_control_rc_car(args.device, stop)), daemon=True)
        control.start()

    if args.no_video:
        stop.wait()
    else:
        process_video_stream(args.cam_url, stop)

    stop.set()
    if control:
        control.join(timeout=3)


if __name__ == "__main__":
    main()
