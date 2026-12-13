cmake_minimum_required(VERSION 4.4.4)
project(
	reach
	VERSION 0.1.0
	HOMEPAGE_URL https://github.com/zuudevs/reach
	LANGUAGES CXX
)

find_package(Python3 REQUIRED COMPONENTS Interpreter)
find_package(SDL3 CONFIG REQUIRED)
find_package(SDL3_ttf CONFIG REQUIRED)
find_package(SDL3_image CONFIG REQUIRED)
find_package(GTest CONFIG REQUIRED)
enable_testing()

file(TO_CMAKE_PATH "${CMAKE_SOURCE_DIR}/.temp" TEMP_DIR)

include("${CMAKE_SOURCE_DIR}/cmake/modules/HandleClangFormat.cmake")
include("${CMAKE_SOURCE_DIR}/cmake/modules/HandleClangTidy.cmake")
include("${CMAKE_SOURCE_DIR}/cmake/modules/Options.cmake")

add_subdirectory("${CMAKE_SOURCE_DIR}/app")

message("")
message("Project Name     : ${CMAKE_PROJECT_NAME}")
message("Build Type       : ${CMAKE_BUILD_TYPE}")
message("Build Tool       : ${CMAKE_GENERATOR}")
message("C++ Compiler     : ${CMAKE_CXX_COMPILER}")
message("System Processor : ${CMAKE_SYSTEM_PROCESSOR}")
message("")