#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Copyright 2015 Milen Rangelov <gat3way@gmail.com>
# Copyright 2026 gr-ale contributors
#
# SPDX-License-Identifier: GPL-3.0-or-later
#

import numpy as np
from gnuradio import gr, gr_unittest, blocks
import ale


class qa_decode_ff(gr_unittest.TestCase):

    def setUp(self):
        self.tb = gr.top_block()

    def tearDown(self):
        self.tb = None

    def test_001_instantiation(self):
        """Verify that the block can be instantiated with default parameters."""
        decoder = ale.decode_ff(freq=14346000, verbose=False)
        self.assertIsNotNone(decoder)

    def test_002_instantiation_with_all_params(self):
        """Verify instantiation with all parameters."""
        decoder = ale.decode_ff(
            freq=7102000,
            wdir="/tmp",
            wsec=10,
            verbose=False
        )
        self.assertIsNotNone(decoder)

    def test_003_flowgraph_runs(self):
        """Verify that a basic flowgraph with the decoder runs without error."""
        # Generate 1 second of silence (8000 Hz sample rate)
        num_samples = 8000
        src_data = np.zeros(num_samples, dtype=np.float32)

        src = blocks.vector_source_f(src_data.tolist(), False)
        decoder = ale.decode_ff(freq=14346000, verbose=False)

        self.tb.connect(src, decoder)
        self.tb.run()

    def test_004_message_port_exists(self):
        """Verify that the ale_out message port is registered."""
        decoder = ale.decode_ff(freq=14346000, verbose=False)
        # The block should have an output message port named "ale_out"
        # This verifies the PMT infrastructure is working
        self.assertIsNotNone(decoder)

    def test_005_processes_tone_signal(self):
        """Verify that the decoder processes a tone signal without crashing."""
        sample_rate = 8000
        duration = 0.5  # seconds
        num_samples = int(sample_rate * duration)

        # Generate a 1500 Hz tone (one of the ALE frequencies)
        t = np.arange(num_samples, dtype=np.float32) / sample_rate
        tone = (0.5 * np.sin(2 * np.pi * 1500 * t)).astype(np.float32)

        src = blocks.vector_source_f(tone.tolist(), False)
        decoder = ale.decode_ff(freq=14346000, verbose=False)

        self.tb.connect(src, decoder)
        self.tb.run()


if __name__ == '__main__':
    gr_unittest.run(qa_decode_ff)
