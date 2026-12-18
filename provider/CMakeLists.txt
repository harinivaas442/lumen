cmake_minimum_required(VERSION 3.20)
project(LumenProvider CXX)

set(CMAKE_CXX_STANDARD 17)
# Static runtime: LogonUI must not depend on a VC++ redistributable.
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded")

add_library(LumenProvider SHARED src/lumen_provider.cpp src/lumen_provider.def)
target_compile_definitions(LumenProvider PRIVATE UNICODE _UNICODE WIN32_LEAN_AND_MEAN)
target_link_libraries(LumenProvider PRIVATE
    ole32 shlwapi secur32 advapi32 gdi32 user32 uuid)
if(MSVC)
    target_compile_options(LumenProvider PRIVATE /W3 /EHsc /guard:cf)
    target_link_options(LumenProvider PRIVATE /DYNAMICBASE /NXCOMPAT /guard:cf)
endif()
set_target_properties(LumenProvider PROPERTIES PREFIX "" OUTPUT_NAME "LumenProvider")
