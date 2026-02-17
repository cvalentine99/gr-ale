/*
 * Copyright 2026 gr-ale contributors
 *
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

namespace py = pybind11;

// Forward declaration of binding functions
void bind_decode_ff(py::module& m);

PYBIND11_MODULE(ale_python, m) {
    m.doc() = "gr-ale: GNU Radio ALE (MIL-STD-188-141A) decoder";
    bind_decode_ff(m);
}
