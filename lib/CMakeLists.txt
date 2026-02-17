# Copyright 2011,2012 Free Software Foundation, Inc.
# Copyright 2026 gr-ale contributors
#
# SPDX-License-Identifier: GPL-3.0-or-later

########################################################################
# Setup library
########################################################################
include(GrPlatform)

list(APPEND ale_sources
    decode_ff_impl.cc
)

set(ale_sources "${ale_sources}" PARENT_SCOPE)
if(NOT ale_sources)
    message(STATUS "No C++ sources... skipping lib/")
    return()
endif()

add_library(gnuradio-ale SHARED ${ale_sources})
target_link_libraries(gnuradio-ale
    gnuradio::gnuradio-runtime
    gnuradio::gnuradio-pmt
    ${Boost_LIBRARIES}
)
target_include_directories(gnuradio-ale
    PUBLIC $<BUILD_INTERFACE:${CMAKE_SOURCE_DIR}/include>
    PUBLIC $<INSTALL_INTERFACE:include>
)
set_target_properties(gnuradio-ale PROPERTIES DEFINE_SYMBOL "gnuradio_ale_EXPORTS")

if(APPLE)
    set_target_properties(gnuradio-ale PROPERTIES
        INSTALL_NAME_DIR "${CMAKE_INSTALL_PREFIX}/lib"
    )
endif()

########################################################################
# Install built library files
########################################################################
install(TARGETS gnuradio-ale
    LIBRARY DESTINATION lib${LIB_SUFFIX}
    ARCHIVE DESTINATION lib${LIB_SUFFIX}
    RUNTIME DESTINATION bin
)
