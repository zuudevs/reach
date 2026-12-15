#!/usr/bin/env cmake -P

# Validates the runtime library copy script.
#
# The script copies the runtime libraries of an executable next to it and
# retries a failed attempt, because anti-virus software and the Windows
# search indexer can hold a transient lock on a freshly written file.

set(failures "")

function(report_failure message)
	set(failures "${failures};${message}" PARENT_SCOPE)
endfunction()

set(script_directory "${CMAKE_CURRENT_LIST_DIR}/../../cmake/scripts")
set(copy_script "${script_directory}/CopyRuntimeDlls.cmake")

if(NOT EXISTS "${copy_script}")
	message(FATAL_ERROR "The runtime copy script is missing: ${copy_script}")
endif()

set(work_directory "${CMAKE_CURRENT_BINARY_DIR}/runtime-copy-test")
file(REMOVE_RECURSE "${work_directory}")
file(MAKE_DIRECTORY "${work_directory}/source")
file(MAKE_DIRECTORY "${work_directory}/destination")

# A missing source must fail the copy instead of passing silently.
set(result 0)
execute_process(
	COMMAND "${CMAKE_COMMAND}"
		"-DFILES=${work_directory}/source/missing.dll"
		"-DDESTINATION=${work_directory}/destination"
		"-DRETRY_ATTEMPTS=1"
		"-DRETRY_DELAY_SECONDS=0"
		-P "${copy_script}"
	RESULT_VARIABLE result
	OUTPUT_VARIABLE output
	ERROR_VARIABLE error
)
if(result EQUAL 0)
	report_failure("the copy of a missing library must fail")
endif()

# The library must be copied next to the executable.
file(WRITE "${work_directory}/source/library.dll" "runtime library content")
execute_process(
	COMMAND "${CMAKE_COMMAND}"
		"-DFILES=${work_directory}/source/library.dll"
		"-DDESTINATION=${work_directory}/destination"
		"-DRETRY_ATTEMPTS=1"
		"-DRETRY_DELAY_SECONDS=0"
		-P "${copy_script}"
	RESULT_VARIABLE result
	OUTPUT_VARIABLE output
	ERROR_VARIABLE error
)
if(NOT result EQUAL 0)
	report_failure("the copy of a runtime library must succeed: ${error}")
endif()
if(NOT EXISTS "${work_directory}/destination/library.dll")
	report_failure("the runtime library was not copied next to the executable")
endif()

file(READ "${work_directory}/destination/library.dll" copied_content)
if(NOT copied_content STREQUAL "runtime library content")
	report_failure("the copied runtime library does not match the source")
endif()

file(REMOVE_RECURSE "${work_directory}")

if(NOT failures STREQUAL "")
	message(FATAL_ERROR "runtime copy test failed:${failures}")
endif()

message("runtime copy test passed")
