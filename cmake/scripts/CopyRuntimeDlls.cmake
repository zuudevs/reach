# Copies the runtime libraries of an executable next to it.
#
# The copy is retried because anti-virus software and the Windows search
# indexer can hold a transient lock on a freshly written file. Windows
# reports that as a sharing violation, and the build fails when the copy is
# attempted only once.
#
# Required variables:
#   FILES       - the libraries to copy
#   DESTINATION - the directory that receives the libraries
#
# Optional variables:
#   EXECUTABLE          - the executable that loads the libraries
#   TRANSITIVE          - "TRUE" to also copy the transitive dependencies
#   VCPKG_EXECUTABLE    - the vcpkg executable that resolves them
#   RETRY_ATTEMPTS      - the number of attempts per copy (default 10)
#   RETRY_DELAY_SECONDS - the delay between attempts (default 1)

if(NOT DEFINED RETRY_ATTEMPTS)
	set(RETRY_ATTEMPTS 10)
endif()
if(NOT DEFINED RETRY_DELAY_SECONDS)
	set(RETRY_DELAY_SECONDS 1)
endif()

# Copies one library and retries while the destination is locked.
function(reach_copy_library library destination attempts delay)
	set(attempt 1)
	while(TRUE)
		execute_process(
			COMMAND "${CMAKE_COMMAND}" -E copy_if_different "${library}" "${destination}"
			RESULT_VARIABLE copy_result
			OUTPUT_VARIABLE copy_output
			ERROR_VARIABLE copy_error
		)
		if(copy_result STREQUAL "0")
			if(NOT copy_output STREQUAL "")
				message("${copy_output}")
			endif()
			return()
		endif()
		if(attempt GREATER_EQUAL attempts)
			message(FATAL_ERROR
				"failed to copy ${library} to ${destination} after ${attempt} attempts: ${copy_error}"
			)
		endif()
		message(STATUS
			"copying ${library} failed (${copy_error}); attempt ${attempt} of ${attempts}"
		)
		execute_process(COMMAND "${CMAKE_COMMAND}" -E sleep "${delay}")
		math(EXPR attempt "${attempt} + 1")
	endwhile()
endfunction()

foreach(library IN LISTS FILES)
	reach_copy_library("${library}" "${DESTINATION}" "${RETRY_ATTEMPTS}" "${RETRY_DELAY_SECONDS}")
endforeach()

if(NOT TRANSITIVE)
	return()
endif()

if(NOT DEFINED EXECUTABLE OR EXECUTABLE STREQUAL "" OR NOT FILES)
	message(FATAL_ERROR
		"the transitive runtime copy needs the executable and its runtime libraries"
	)
endif()

if(NOT DEFINED VCPKG_EXECUTABLE OR VCPKG_EXECUTABLE STREQUAL ""
		OR NOT EXISTS "${VCPKG_EXECUTABLE}")
	message(FATAL_ERROR
		"the transitive runtime copy needs the vcpkg executable, but "
		"'${VCPKG_EXECUTABLE}' was not found"
	)
endif()

# The runtime libraries are installed next to each other, so the directory of
# the first library is the installed binary directory that holds the
# transitive dependencies as well.
list(GET FILES 0 _first_library)
get_filename_component(_installed_bin_dir "${_first_library}" DIRECTORY)

set(attempt 1)
while(TRUE)
	execute_process(
		COMMAND "${VCPKG_EXECUTABLE}" z-applocal
			"--target-binary=${EXECUTABLE}"
			"--installed-bin-dir=${_installed_bin_dir}"
		RESULT_VARIABLE applocal_result
		OUTPUT_VARIABLE applocal_output
		ERROR_VARIABLE applocal_error
	)
	if(applocal_result STREQUAL "0")
		if(NOT applocal_output STREQUAL "")
			message("${applocal_output}")
		endif()
		break()
	endif()
	if(attempt GREATER_EQUAL RETRY_ATTEMPTS)
		message(FATAL_ERROR
			"failed to copy the transitive runtime libraries of ${EXECUTABLE} "
			"after ${attempt} attempts: ${applocal_error}"
		)
	endif()
	message(STATUS
		"copying the transitive runtime libraries of ${EXECUTABLE} failed "
		"(${applocal_error}); attempt ${attempt} of ${RETRY_ATTEMPTS}"
	)
	execute_process(COMMAND "${CMAKE_COMMAND}" -E sleep "${RETRY_DELAY_SECONDS}")
	math(EXPR attempt "${attempt} + 1")
endwhile()
