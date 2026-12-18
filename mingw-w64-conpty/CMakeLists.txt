cmake_minimum_required(VERSION 3.20)
project(conpty LANGUAGES C CXX)

include(GNUInstallDirs)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

set(_ORIG_CMAKE_FIND_LIBRARY_SUFFIXES ${CMAKE_FIND_LIBRARY_SUFFIXES})
set(CMAKE_FIND_LIBRARY_SUFFIXES .a)
find_library(ICU_I18N_STATIC NAMES icuin REQUIRED)
find_library(ICU_UC_STATIC NAMES icuuc REQUIRED)
find_library(ICU_DATA_STATIC NAMES icudt REQUIRED)
set(CMAKE_FIND_LIBRARY_SUFFIXES ${_ORIG_CMAKE_FIND_LIBRARY_SUFFIXES})

find_package(fmt CONFIG REQUIRED)

option(ENABLE_TRACING "Enable TraceLogging/Telemetry features" ON)
option(ENABLE_TESTS "Enable Unit Testing" OFF)

set(CONPTY_SOURCES
    "${CMAKE_CURRENT_SOURCE_DIR}/src/server/DeviceHandle.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/server/WinNTControl.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/winconpty/winconpty.cpp"
)

add_library(conpty_objs OBJECT ${CONPTY_SOURCES})

target_include_directories(conpty_objs PRIVATE
    "${CMAKE_CURRENT_SOURCE_DIR}/src/inc"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/winconpty"
    "${CMAKE_CURRENT_SOURCE_DIR}/dep"
    "${CMAKE_CURRENT_SOURCE_DIR}/dep/Console"
    "${CMAKE_CURRENT_SOURCE_DIR}/dep/NT"
    "${CMAKE_CURRENT_SOURCE_DIR}/dep/Win32K"
    "${CMAKE_CURRENT_SOURCE_DIR}/oss/chromium"
)

target_compile_definitions(conpty_objs PRIVATE
    UNICODE
    _UNICODE
)

if(CMAKE_SYSTEM_PROCESSOR MATCHES "ARM64|aarch64")
    target_compile_definitions(conpty_objs PRIVATE _M_ARM64)
elseif(CMAKE_SYSTEM_PROCESSOR MATCHES "AMD64|x86_64")
    target_compile_definitions(conpty_objs PRIVATE _M_AMD64)
else()
    target_compile_definitions(conpty_objs PRIVATE _M_IX86)
endif()

target_compile_options(conpty_objs PRIVATE
    -fms-extensions
    -Wno-nonportable-include-path
    -Wno-ignored-attributes
    -Wno-pragma-pack
    -Wno-unknown-pragmas
)

add_library(conpty SHARED $<TARGET_OBJECTS:conpty_objs>)

set_target_properties(conpty PROPERTIES
    PREFIX ""
    OUTPUT_NAME "conpty"
    SUFFIX ".dll"
    IMPORT_PREFIX "lib"
    IMPORT_SUFFIX ".dll.a"
)

target_link_options(conpty PRIVATE
    -fuse-ld=lld
    -static
)

target_link_libraries(conpty PRIVATE
    fmt::fmt
    kernel32
    ntdll
    advapi32
    user32
    ole32
    uuid
)

add_library(conpty_static STATIC $<TARGET_OBJECTS:conpty_objs>)

set_target_properties(conpty_static PROPERTIES
    PREFIX "lib"
    OUTPUT_NAME "conpty"
    SUFFIX ".a"
)


file(GLOB_RECURSE OPENCONSOLE_SOURCES
    "${CMAKE_CURRENT_SOURCE_DIR}/src/audio/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/buffer/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/host/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/interactivity/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/interactivity/base/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/interactivity/win32/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/propslib/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/renderer/base/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/renderer/gdi/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/renderer/vt/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/renderer/wddmcon/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/server/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/terminal/adapter/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/terminal/input/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/terminal/parser/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/tsf/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/types/*.cpp"
)

list(FILTER OPENCONSOLE_SOURCES EXCLUDE REGEX ".*/((ut|ft)_[^/]*|.*Tests?|mock|fuzzer)/.*")
list(FILTER OPENCONSOLE_SOURCES EXCLUDE REGEX ".*/([Oo]ne[Cc]ore|UWP|WinRT)/.*")
list(FILTER OPENCONSOLE_SOURCES EXCLUDE REGEX ".*/src/host/exe/.*")

set(OPENCONSOLE_RC "${CMAKE_CURRENT_SOURCE_DIR}/src/host/exe/Host.EXE.rc")


# Auto-generate FeatureFlags.h from all Feature_* references in src/
file(GLOB_RECURSE ALL_SRC_FILES FOLLOW_SYMLINKS
    "${CMAKE_CURRENT_SOURCE_DIR}/src/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/*.h"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/*.hpp"
)

set(FEATURE_FLAGS_LIST "")
foreach(SRC_FILE ${ALL_SRC_FILES})
    file(STRINGS "${SRC_FILE}" MATCHED_LINES REGEX "Feature_[A-Za-z0-9_]+")
    if(MATCHED_LINES)
        string(REGEX MATCHALL "Feature_[A-Za-z0-9_]+" FOUND_FLAGS "${MATCHED_LINES}")
        list(APPEND FEATURE_FLAGS_LIST ${FOUND_FLAGS})
    endif()
endforeach()

list(REMOVE_DUPLICATES FEATURE_FLAGS_LIST)
list(SORT FEATURE_FLAGS_LIST)

set(FEATURE_FLAGS_CONTENT "#pragma once\n\n")
foreach(FLAG ${FEATURE_FLAGS_LIST})
    string(APPEND FEATURE_FLAGS_CONTENT
        "struct ${FLAG} { static constexpr bool IsEnabled() noexcept { return true; } };\n"
    )
endforeach()

file(WRITE "${CMAKE_CURRENT_SOURCE_DIR}/src/inc/FeatureFlags.h" "${FEATURE_FLAGS_CONTENT}")

find_program(WIDL_EXECUTABLE NAMES widl REQUIRED)

add_custom_command(
    OUTPUT "${CMAKE_CURRENT_SOURCE_DIR}/src/server/IConsoleHandoff.h"
    COMMAND "${WIDL_EXECUTABLE}"
        -h -o "${CMAKE_CURRENT_SOURCE_DIR}/src/server/IConsoleHandoff.h"
        -I "${CMAKE_CURRENT_SOURCE_DIR}/src/inc"
        -I "${CMAKE_CURRENT_SOURCE_DIR}/src/host/proxy"
        "${CMAKE_CURRENT_SOURCE_DIR}/src/host/proxy/IConsoleHandoff.idl"
    DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/src/host/proxy/IConsoleHandoff.idl"
    COMMENT "Generating IConsoleHandoff.h with widl"
)

add_custom_target(generate_handoff_header ALL
    DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/src/server/IConsoleHandoff.h"
)


add_executable(OpenConsole WIN32
    "${CMAKE_CURRENT_SOURCE_DIR}/src/host/exe/exemain.cpp"
    ${OPENCONSOLE_SOURCES}
    ${OPENCONSOLE_RC}
)

add_dependencies(OpenConsole generate_handoff_header)

target_include_directories(OpenConsole PRIVATE
    "${CMAKE_CURRENT_SOURCE_DIR}/src/inc"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/host"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/host/exe"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/buffer/out"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/propslib"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/renderer/inc"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/server"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/terminal/adapter"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/terminal/input"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/terminal/parser"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/types/inc"
    "${CMAKE_CURRENT_SOURCE_DIR}/dep"
    "${CMAKE_CURRENT_SOURCE_DIR}/dep/Console"
    "${CMAKE_CURRENT_SOURCE_DIR}/dep/NT"
    "${CMAKE_CURRENT_SOURCE_DIR}/dep/Win32K"
    "${CMAKE_CURRENT_SOURCE_DIR}/oss/chromium"
    "${CMAKE_CURRENT_SOURCE_DIR}/oss/pcg/include"
)

target_compile_definitions(OpenConsole PRIVATE
    UNICODE
    _UNICODE
    WIN32_LEAN_AND_MEAN
    EXTERNAL_BUILD
    TIL_NO_TELEMETRY
    U_STATIC_IMPLEMENTATION
)

if(ENABLE_TRACING)
    target_compile_definitions(OpenConsole PRIVATE
        ENABLE_TRACING
    )
endif()

if(ENABLE_TESTS)
    target_compile_definitions(OpenConsole PRIVATE
        UNIT_TESTING
    )
endif()

if(CMAKE_SYSTEM_PROCESSOR MATCHES "ARM64|aarch64")
    target_compile_definitions(OpenConsole PRIVATE _M_ARM64)
elseif(CMAKE_SYSTEM_PROCESSOR MATCHES "AMD64|x86_64")
    target_compile_definitions(OpenConsole PRIVATE _M_AMD64 _M_X64)
    target_compile_options(OpenConsole PRIVATE -mavx -mavx2)
else()
    target_compile_definitions(OpenConsole PRIVATE _M_IX86)
endif()

target_compile_options(OpenConsole PRIVATE
    -fms-extensions
    -Wno-braced-scalar-init
    -Wno-deprecated-declarations
    -Wno-deprecated-this-capture
    -Wno-extern-c-compat
    -Wno-ignored-attributes
    -Wno-microsoft-sealed
    -Wno-nonportable-include-path
    -Wno-pragma-pack
    -Wno-sizeof-array-div
    -Wno-unknown-pragmas
    -Wno-unused-result
    -Wno-unused-value
)

target_link_options(OpenConsole PRIVATE
    -fuse-ld=lld
    -static
    -municode
)

target_link_libraries(OpenConsole PRIVATE
    fmt::fmt
    "${ICU_I18N_STATIC}"
    "${ICU_UC_STATIC}"
    "${ICU_DATA_STATIC}"

    kernel32
    ntdll
    advapi32
    user32
    gdi32
    imm32
    ole32
    oleaut32
    uuid
    comctl32
    uxtheme
    shlwapi
    propsys
    winmm
    dwmapi
    dwrite
    d2d1
    dxgi
    d3d11
    onecore
    uiautomationcore
)

install(TARGETS conpty conpty_static OpenConsole
    RUNTIME DESTINATION "${CMAKE_INSTALL_BINDIR}"
    ARCHIVE DESTINATION "${CMAKE_INSTALL_LIBDIR}"
)

install(FILES "${CMAKE_CURRENT_SOURCE_DIR}/src/winconpty/winconpty.h"
    DESTINATION "${CMAKE_INSTALL_INCLUDEDIR}"
)
