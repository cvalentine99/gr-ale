/*
 * Copyright 2026 gr-ale contributors
 *
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <ale/decode_ff.h>

namespace py = pybind11;

void bind_decode_ff(py::module& m) {
    using decode_ff = gr::ale::decode_ff;

    py::class_<decode_ff,
               gr::sync_block,
               gr::block,
               gr::basic_block,
               std::shared_ptr<decode_ff>>(m, "decode_ff")
        .def(py::init(&decode_ff::make),
             py::arg("freq") = 0,
             py::arg("wdir") = "",
             py::arg("wsec") = 0,
             py::arg("verbose") = true,
             R"doc(
Create an ALE (MIL-STD-188-141A) decoder block.

Parameters
----------
freq : int
    Frequency label in Hz (included in output messages).
wdir : str
    Directory for WAV voice recordings. Empty string disables recording.
wsec : int
    Duration in seconds to record after call establishment.
verbose : bool
    When True, prints decoded messages to stdout for backward compatibility.

Notes
-----
Decoded ALE events are emitted as PMT dictionaries on the "ale_out"
message port. Each dictionary contains keys: type, from, to, frequency,
ber, timestamp.

Input: float audio samples at 8000 Hz from USB demodulator.
Output: none (sink block). Events on "ale_out" message port.
)doc");
}
