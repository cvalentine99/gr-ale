include(FindPkgConfig)
pkg_check_modules(PC_ALE ale)

find_path(
    ALE_INCLUDE_DIRS
    NAMES ale/api.h
    HINTS $ENV{ALE_DIR}/include
        ${PC_ALE_INCLUDEDIR}
    PATHS ${CMAKE_INSTALL_PREFIX}/include
          /usr/local/include
          /usr/include
)

find_library(
    ALE_LIBRARIES
    NAMES gnuradio-ale
    HINTS $ENV{ALE_DIR}/lib
        ${PC_ALE_LIBDIR}
    PATHS ${CMAKE_INSTALL_PREFIX}/lib
          ${CMAKE_INSTALL_PREFIX}/lib64
          /usr/local/lib
          /usr/local/lib64
          /usr/lib
          /usr/lib64
)

include(FindPackageHandleStandardArgs)
find_package_handle_standard_args(ale DEFAULT_MSG ALE_LIBRARIES ALE_INCLUDE_DIRS)
mark_as_advanced(ALE_LIBRARIES ALE_INCLUDE_DIRS)
