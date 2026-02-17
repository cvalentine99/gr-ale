# Copyright 2026 gr-ale contributors
#
# SPDX-License-Identifier: GPL-3.0-or-later

########################################################################
# Build pybind11 bindings
########################################################################
pybind11_add_module(ale_python
    python_bindings.cc
    bind_decode_ff.cc
)

target_link_libraries(ale_python PRIVATE
    gnuradio-ale
    gnuradio::gnuradio-runtime
    gnuradio::gnuradio-pmt
)

target_include_directories(ale_python PRIVATE
    ${CMAKE_SOURCE_DIR}/include
    ${GNURADIO_ALL_INCLUDE_DIRS}
)

# Install into the ale Python package directory
install(TARGETS ale_python
    LIBRARY DESTINATION ${GR_PYTHON_DIR}/ale
)
