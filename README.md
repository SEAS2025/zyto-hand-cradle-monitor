# ZYTO Hand Cradle Live Monitor

Open-source tools to read galvanic skin response (GSR) data from the **ZYTO Hand Cradle** over USB serial and visualize live estimated resistance per contact.

## Hardware

- ZYTO Hand Cradle (FTDI FT232R USB UART)
- USB VID:PID `0403:6001`
- Windows 10/11 recommended

## Requirements

- Python 3.10+
- FTDI drivers (installed automatically by ZYTO software, or from FTDI)

```bash
pip install -r requirements.txt
```

## Live graph

Close any ZYTO official app before running (only one program can use the COM port).

```bash
python live_graph.py --port COM13
```

Options:

- `--delta` — plot change from a 5-second rolling baseline (ohm), best for tiny shifts
- `--full-scale` — wide Y axis instead of micro zoom

Windows shortcut:

```bat
start_live_graph.bat
```

## Protocol notes

Reverse-engineered from public ZYTO V&V test app behavior:

- **19200 baud**, 8N1
- Streaming tag/value byte pairs at ~50 Hz
- Contacts 1–6 encoded in tag bytes (`tag % 64` mapping)
- Resistance is **estimated** using a 47 kΩ calibration reference (reading ≈ 32)

This project is not affiliated with ZYTO Technologies.

## Files

| File | Description |
|------|-------------|
| `cradle_parser.py` | Serial stream parser |
| `live_graph.py` | Live multi-contact matplotlib chart |
| `serial_monitor.py` | Raw hex serial sniffer |

## Disclaimer

For research and educational use. The Hand Cradle is an FDA-cleared GSR device; this software is not a medical product.