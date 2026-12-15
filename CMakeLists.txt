cmake_minimum_required(VERSION 4.4.4)

# Reach copies the runtime libraries of every executable next to it with its
# own post-build step. The vcpkg applocal step would copy the same files a
# second time, and its copy cannot be retried when a file scanner holds a
# transient lock on the destination.
set(VCPKG_APPLOCAL_DEPS OFF CACHE BOOL "Copy the runtime dependencies next to each executable")
project(
	reach
	VERSION 1.0.0
	HOMEPAGE_URL https://github.com/zuudevs/reach
	LANGUAGES CXX
)

find_package(Python3 REQUIRED COMPONENTS Interpreter)
find_package(SDL3 CONFIG REQUIRED)
find_package(SDL3_ttf CONFIG REQUIRED)
find_package(SDL3_image CONFIG REQUIRED)
find_package(GTest CONFIG REQUIRED)
find_package(Git REQUIRED)
enable_testing()

file(TO_CMAKE_PATH "${CMAKE_SOURCE_DIR}/.temp" TEMP_DIR)

include("${CMAKE_SOURCE_DIR}/cmake/modules/HandleClangFormat.cmake")
include("${CMAKE_SOURCE_DIR}/cmake/modules/HandleClangTidy.cmake")
include("${CMAKE_SOURCE_DIR}/cmake/modules/HandleLint.cmake")
include("${CMAKE_SOURCE_DIR}/cmake/modules/HandleReleaseFlags.cmake")
include("${CMAKE_SOURCE_DIR}/cmake/modules/HandleRuntimeCopy.cmake")
include("${CMAKE_SOURCE_DIR}/cmake/modules/HandleSanitizers.cmake")
include("${CMAKE_SOURCE_DIR}/cmake/modules/HandleCoverage.cmake")
include("${CMAKE_SOURCE_DIR}/cmake/modules/Options.cmake")
include("${CMAKE_SOURCE_DIR}/cmake/modules/Variables.cmake")

add_subdirectory("${CMAKE_SOURCE_DIR}/app")

add_subdirectory("${CMAKE_SOURCE_DIR}/tests/unit")
add_subdirectory("${CMAKE_SOURCE_DIR}/tests/integration")

if(REACH_BUILD_BENCHMARKS)
	include("${CMAKE_SOURCE_DIR}/cmake/modules/HandleBenchmarks.cmake")
	add_subdirectory("${CMAKE_SOURCE_DIR}/benchmarks")
	reach_add_benchmark_test_report_target()
endif()

include("${CMAKE_SOURCE_DIR}/cmake/modules/HandleTests.cmake")

if(ENABLE_COVERAGE)
	reach_add_coverage_test_report_target()
endif()

add_dependencies(unit-test-report reach_unit_tests)
add_dependencies(integration-test-report reach reach_integration_tests)
if(ENABLE_SANITIZERS)
	add_dependencies(
		sanitizer-test-report
		reach
		reach_unit_tests
		reach_integration_tests
	)
endif()
add_dependencies(test-report reach reach_unit_tests reach_integration_tests)

message("")
message(STATUS "Project Name     : ${CMAKE_PROJECT_NAME}")
message(STATUS "Build Type       : ${CMAKE_BUILD_TYPE}")
message(STATUS "Build Tool       : ${CMAKE_GENERATOR}")
message(STATUS "C++ Compiler     : ${CMAKE_CXX_COMPILER}")
message(STATUS "System Processor : ${CMAKE_SYSTEM_PROCESSOR}")
message(STATUS "Git commit hash  : ${GIT_COMMIT_HASH}")
message("")