"""Simple serial monitor for ZYTO Hand Cradle traffic."""

import serial
import serial.tools.list_ports
import time
from datetime import datetime

BAUD = 19200
PORT = None


def find_port():
    for p in serial.tools.list_ports.comports():
        if p.vid == 0x0403 and p.pid == 0x6001:
            return p.device
    names = serial.tools.list_ports.comports()
    return names[0].device if names else None


def main():
    port = PORT or find_port()
    if not port:
        raise SystemExit("No serial port found")
    ser = serial.Serial(port, BAUD, timeout=0.1)
    ser.dtr = True
    ser.rts = True
    print(f"Listening on {port} @ {BAUD} (Ctrl+C to stop)")
    try:
        while True:
            if ser.in_waiting:
                data = ser.read(ser.in_waiting)
                ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
                print(f"[{ts}] {len(data):4d} bytes  {data.hex()}")
            time.sleep(0.01)
    finally:
        ser.close()


if __name__ == "__main__":
    main()