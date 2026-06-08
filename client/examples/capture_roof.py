"""
Scripting API demo (MVP sketch).
Once installed: python -m examples.capture_roof
"""
import asyncio
from esp32_vehicle_client.comms.transport import SerialTransport
from esp32_vehicle_client.comms.device import ESPDevice
from esp32_vehicle_client.models.signal import DBC
from esp32_vehicle_client.utils import load_dbc_text


async def main():
    port = "/dev/ttyUSB0"
    dbc = DBC()
    txt = load_dbc_text("volvo_c70_2000.dbc")
    if txt:
        dbc.load_dbc(txt)
    transport = SerialTransport(port)
    dev = ESPDevice(transport, host_dbc=dbc)
    await dev.connect()
    print("Connected")
    print(await dev.reconfigure_can(250000))
    print(await dev.volvo_diagnostic_mode())
    # In real: await for frames etc.
    await dev.close()


if __name__ == "__main__":
    asyncio.run(main())
