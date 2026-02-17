# Copyright 2011 Free Software Foundation, Inc.
# Copyright 2026 gr-ale contributors
#
# SPDX-License-Identifier: GPL-3.0-or-later

########################################################################
# Include python install macros
########################################################################
include(GrPython)
if(NOT PYTHONINTERP_FOUND)
    return()
endif()

########################################################################
# Install python sources
########################################################################
GR_PYTHON_INSTALL(
    FILES
    __init__.py
    DESTINATION ${GR_PYTHON_DIR}/ale
)

########################################################################
# Build and install pybind11 bindings
########################################################################
add_subdirectory(bindings)

########################################################################
# Handle the unit tests
########################################################################
include(GrTest)

set(GR_TEST_TARGET_DEPS gnuradio-ale)
set(GR_TEST_PYTHON_DIRS ${CMAKE_BINARY_DIR}/python)
GR_ADD_TEST(qa_decode_ff ${PYTHON_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/qa_decode_ff.py)
