#!/usr/bin/env python3
##################################################
# Multi-channel ALE decoder for RTL-SDR
#
# Original: Milen Rangelov <gat3way@gmail.com>, 2015
# Updated for Python 3 and gr-ale 1.0, 2026
##################################################

import argparse
import math
import sys

from gnuradio import blocks
from gnuradio import filter as gr_filter
from gnuradio import gr
from gnuradio.filter import firdes
import ale

try:
    import osmosdr
except ImportError:
    print("Error: gr-osmosdr is required for RTL-SDR support.")
    print("Install with: sudo apt install gr-osmosdr")
    sys.exit(1)


def find_center_frequency(freqs):
    """Find the MHz band with the most frequencies to use as center."""
    best_count = 0
    best_mhz = 0
    for mhz in range(2, 30):
        center = mhz * 1_000_000
        count = sum(1 for f in freqs if abs(center - f) < 1_000_000)
        if count > best_count:
            best_count = count
            best_mhz = mhz
    return best_mhz * 1_000_000


class ALEMonitor(gr.top_block):

    def __init__(self, args):
        gr.top_block.__init__(self, "ALE Monitor")

        self.base = args.offset

        if args.freqfile:
            freqs, names = self._load_frequency_file(args.freqfile)
            self.center = find_center_frequency(freqs)
            self.channels = []
            for i, freq in enumerate(freqs):
                if abs(freq - self.center) < 1_000_000:
                    self.channels.append(freq - self.center)
                    print(f"Channel: {freq} Hz [{names[i]}]")
        else:
            self.center = int(math.floor(args.freq / 1_000_000)) * 1_000_000
            self.channels = [args.freq - self.center]
            print(f"Channel: {args.freq} Hz")

        # SDR source
        samp_rate = 2_000_000
        audio_rate = 48_000
        decimation = samp_rate // audio_rate

        self.source = osmosdr.source(args=f"numchan=1 rtl={args.device}")
        self.source.set_sample_rate(samp_rate)
        self.source.set_center_freq(self.base + self.center, 0)
        self.source.set_freq_corr(args.ppm, 0)
        self.source.set_dc_offset_mode(0, 0)
        self.source.set_iq_balance_mode(0, 0)
        self.source.set_gain_mode(False, 0)
        self.source.set_gain(args.gain, 0)
        self.source.set_if_gain(args.gain, 0)
        self.source.set_bb_gain(args.gain, 0)

        # Per-channel processing
        xlate_taps = firdes.complex_band_pass(1, samp_rate, 100, audio_rate, 2000)

        for ch_offset in self.channels:
            freq_abs = self.center + ch_offset

            xlate = gr_filter.freq_xlating_fir_filter_ccc(
                decimation, xlate_taps, ch_offset, samp_rate)

            bpf = gr_filter.fir_filter_ccf(6, firdes.band_pass(
                10, audio_rate, 100, 4000, 200, firdes.WIN_HAMMING, 6.76))

            to_real = blocks.complex_to_real(1)

            decoder = ale.decode_ff(
                freq=freq_abs,
                wdir=args.wavdir,
                wsec=args.wavsec,
                verbose=True
            )

            self.connect(self.source, xlate, bpf, to_real, decoder)

    def _load_frequency_file(self, path):
        """Load frequencies from a text file (one per line, optional name after space)."""
        freqs = []
        names = []
        with open(path, "r") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split(None, 1)
                try:
                    freqs.append(int(parts[0]))
                    names.append(parts[1] if len(parts) > 1 else "")
                except ValueError:
                    print(f"Warning: skipping invalid line: {line}")
        return freqs, names


def main():
    parser = argparse.ArgumentParser(
        description="Multi-channel ALE (MIL-STD-188-141A) decoder using RTL-SDR")
    parser.add_argument("-d", "--device", type=str, default="0",
                        help="RTL-SDR device index or serial (default: 0)")
    parser.add_argument("-o", "--offset", type=int, default=0,
                        help="Upconverter LO frequency in Hz (default: 0)")
    parser.add_argument("-p", "--ppm", type=float, default=0.0,
                        help="Frequency correction in PPM")
    parser.add_argument("-g", "--gain", type=float, default=10.0,
                        help="Receiver gain in dB")
    parser.add_argument("-f", "--freq", type=int, default=14_346_000,
                        help="Single frequency in Hz")
    parser.add_argument("-F", "--freqfile", type=str, default="",
                        help="File with frequency list (one per line)")
    parser.add_argument("-w", "--wavdir", type=str, default="",
                        help="Directory to save WAV recordings")
    parser.add_argument("-s", "--wavsec", type=int, default=0,
                        help="Record N seconds of voice after call establishment")
    args = parser.parse_args()

    tb = ALEMonitor(args)
    print("Starting ALE monitor... Press Ctrl+C to stop.")
    try:
        tb.start()
        tb.wait()
    except KeyboardInterrupt:
        print("\nStopping...")
        tb.stop()
        tb.wait()


if __name__ == "__main__":
    main()
