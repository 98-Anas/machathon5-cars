# machathon5-cars
This repo contains the hardware system documentation and code for the machathon 5.00 cars.

## Host script

`host/ArdBLE&ESP32_host.py` drives a car over Bluetooth LE from the keyboard (W/S throttle, A/D steering, Esc to quit) and shows its ESP32-CAM stream at the same time. Put your own processing in `process_frame`.

```bash
uv sync
uv run python "host/ArdBLE&ESP32_host.py" --device "Car 3" --cam-url http://<camera-ip>:81/stream
uv run python "host/ArdBLE&ESP32_host.py" --no-video     # drive only
uv run python "host/ArdBLE&ESP32_host.py" --no-control   # video only
uv run pytest                                            # tests, no car needed
```

The `keyboard` package needs root on Linux and does not work on macOS.
