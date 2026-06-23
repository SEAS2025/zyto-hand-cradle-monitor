#!/usr/bin/env python3
"""Live resistance graph for ZYTO Hand Cradle contacts."""

from __future__ import annotations

import argparse
import statistics
import sys
import threading
import time
from collections import deque

import matplotlib.pyplot as plt
import serial
import serial.tools.list_ports
from matplotlib.animation import FuncAnimation
from matplotlib.ticker import MaxNLocator, ScalarFormatter

from cradle_parser import CradleStreamParser

CONTACT_LABELS = {
    1: "Contact 1 (left finger)",
    2: "Contact 2",
    3: "Contact 3",
    4: "Contact 4",
    5: "Contact 5 (right finger)",
    6: "Contact 6 (palm)",
}
CONTACT_COLORS = ["#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4", "#42d4f4"]
HISTORY_SECONDS = 30
BAUD = 19200
MIN_SPAN_KOHM = 0.08
MIN_SPAN_FRACTION = 0.002
PADDING_FRACTION = 0.08
DELTA_WINDOW_SECONDS = 5.0


def find_ftdi_port(preferred: str | None = None) -> str:
    ports = list(serial.tools.list_ports.comports())
    ftdi = [p for p in ports if p.vid == 0x0403 and p.pid == 0x6001]
    if preferred and preferred in {p.device for p in ports}:
        return preferred
    if ftdi:
        return ftdi[0].device
    if preferred:
        return preferred
    if ports:
        return ports[0].device
    raise RuntimeError("No serial ports found. Is the Hand Cradle plugged in?")


def compute_zoom_ylim(values: list[float]) -> tuple[float, float]:
    if not values:
        return 0.0, 1.0
    vmin, vmax = min(values), max(values)
    span = vmax - vmin
    mean = statistics.fmean(values)
    min_span = max(MIN_SPAN_KOHM, mean * MIN_SPAN_FRACTION)
    if span < min_span:
        half = min_span / 2.0
        return mean - half, mean + half
    padding = max(span * PADDING_FRACTION, min_span * 0.05)
    return vmin - padding, vmax + padding


def values_for_plot(xs, ys_ohms, t_max, delta_mode):
    points = [(x, y / 1000.0) for x, y in zip(xs, ys_ohms) if y is not None]
    if not points:
        return [], [], None
    if not delta_mode:
        return [p[0] for p in points], [p[1] for p in points], None
    window_start = max(0.0, t_max - DELTA_WINDOW_SECONDS)
    baseline_vals = [p[1] for p in points if p[0] >= window_start] or [p[1] for p in points]
    baseline = statistics.fmean(baseline_vals)
    return [p[0] for p in points], [(p[1] - baseline) * 1000.0 for p in points], baseline


class CradleReader:
    def __init__(self, port: str):
        self.port = port
        self.parser = CradleStreamParser()
        self.lock = threading.Lock()
        self.running = False
        self.error = None
        self.times = {}
        self.ohms = {}
        self.latest_raw = {}
        self.latest_ohms = {}
        self.sample_count = 0
        self.start_time = time.time()
        self._thread = None
        self._serial = None

    def _ensure_contact(self, contact: int):
        if contact not in self.times:
            max_len = HISTORY_SECONDS * 60
            self.times[contact] = deque(maxlen=max_len)
            self.ohms[contact] = deque(maxlen=max_len)

    def start(self):
        self.running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self.running = False
        if self._serial and self._serial.is_open:
            try:
                self._serial.close()
            except serial.SerialException:
                pass

    def _run(self):
        try:
            self._serial = serial.Serial(self.port, BAUD, timeout=0.05)
            self._serial.dtr = True
            self._serial.rts = True
            self._serial.reset_input_buffer()
        except serial.SerialException as exc:
            self.error = f"Could not open {self.port}: {exc}\nClose the ZYTO app and retry."
            self.running = False
            return
        while self.running:
            try:
                chunk = self._serial.read(self._serial.in_waiting or 1)
            except serial.SerialException as exc:
                self.error = str(exc)
                self.running = False
                break
            if not chunk:
                continue
            now = time.time() - self.start_time
            samples = self.parser.feed(chunk)
            if not samples:
                continue
            with self.lock:
                for contact, raw_value, est_ohms in samples:
                    self._ensure_contact(contact)
                    self.times[contact].append(now)
                    self.ohms[contact].append(est_ohms)
                    self.latest_raw[contact] = raw_value
                    self.latest_ohms[contact] = est_ohms
                    self.sample_count += 1


def main():
    parser = argparse.ArgumentParser(description="Live ZYTO Hand Cradle resistance graph")
    parser.add_argument("--port", help="Serial port (default: auto-detect FTDI cradle)")
    parser.add_argument("--delta", action="store_true", help="Plot ohm delta from rolling baseline")
    parser.add_argument("--full-scale", action="store_true", help="Use wide Y axis instead of micro zoom")
    args = parser.parse_args()

    try:
        port = find_ftdi_port(args.port)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1

    reader = CradleReader(port)
    reader.start()
    time.sleep(0.5)
    if reader.error:
        print(reader.error, file=sys.stderr)
        return 1

    contacts = sorted(CONTACT_LABELS)
    fig, axes = plt.subplots(len(contacts), 1, sharex=True, figsize=(11, 9), constrained_layout=True)
    if len(contacts) == 1:
        axes = [axes]
    lines = {}
    status_text = fig.text(0.01, 0.995, "", ha="left", va="top", fontsize=10, family="monospace")
    y_label = "delta (ohm)" if args.delta else "kOhm (micro zoom)"
    for ax, contact in zip(axes, contacts):
        color = CONTACT_COLORS[(contact - 1) % len(CONTACT_COLORS)]
        (line,) = ax.plot([], [], color=color, linewidth=1.5)
        ax.set_ylabel(y_label, fontsize=9)
        ax.set_title(CONTACT_LABELS[contact], loc="left", fontsize=10)
        ax.grid(True, alpha=0.35, linestyle="--", linewidth=0.6)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=6))
        ax.yaxis.set_major_formatter(ScalarFormatter(useOffset=False))
        lines[contact] = line
    axes[-1].set_xlabel("Time (seconds)")
    fig.suptitle("ZYTO Hand Cradle - Live Resistance", fontsize=13, fontweight="bold")
    baselines = {}

    def update(_frame):
        with reader.lock:
            if reader.error:
                status_text.set_text(f"ERROR: {reader.error}")
                return list(lines.values())
            active = sorted(reader.times.keys())
            t_max = time.time() - reader.start_time
            t_min = max(0.0, t_max - HISTORY_SECONDS)
            for contact, line in lines.items():
                ax = axes[contact - 1]
                if contact not in reader.times or not reader.times[contact]:
                    line.set_data([], [])
                    ax.set_xlim(t_min, max(t_min + 1, t_max))
                    ax.set_ylim(-5, 5 if args.delta else 1)
                    continue
                xs, ys, baseline = values_for_plot(list(reader.times[contact]), list(reader.ohms[contact]), t_max, args.delta)
                baselines[contact] = baseline
                line.set_data(xs, ys)
                ax.set_xlim(t_min, max(t_min + 1, t_max))
                if ys:
                    if args.full_scale:
                        ymin, ymax = max(0, min(ys) * 0.85), max(ys) * 1.15 + 0.001
                        if ymax - ymin < 1:
                            ymax = ymin + 1
                    elif args.delta:
                        span = max(ys) - min(ys)
                        min_span = max(2.0, abs(statistics.fmean(ys)) * 0.05)
                        if span < min_span:
                            mid = statistics.fmean(ys)
                            half = min_span / 2.0
                            ymin, ymax = mid - half, mid + half
                        else:
                            pad = max(span * PADDING_FRACTION, 0.5)
                            ymin, ymax = min(ys) - pad, max(ys) + pad
                    else:
                        ymin, ymax = compute_zoom_ylim(ys)
                    ax.set_ylim(ymin, ymax)
            parts = [f"Port: {port} @ {BAUD} baud", f"Samples: {reader.sample_count}", f"Active: {', '.join(map(str, active)) or 'waiting...'}"]
            for contact in active:
                ohms = reader.latest_ohms.get(contact)
                raw = reader.latest_raw.get(contact, 0)
                label = CONTACT_LABELS.get(contact, f"C{contact}")
                if ohms is None:
                    parts.append(f"{label}: raw={raw}")
                else:
                    line = f"{label}: {ohms/1000:.3f} kOhm (raw={raw})"
                    if args.delta and baselines.get(contact) is not None:
                        line += f", delta={ohms - baselines[contact]*1000:+.1f} ohm"
                    parts.append(line)
            status_text.set_text("\n".join(parts))
        return list(lines.values())

    ani = FuncAnimation(fig, update, interval=50, blit=False, cache_frame_data=False)
    fig.canvas.mpl_connect("close_event", lambda _e: reader.stop())
    try:
        plt.show()
    finally:
        reader.stop()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())