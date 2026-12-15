include_guard(GLOBAL)

get_filename_component(
	REACH_RUNTIME_COPY_SCRIPT
	"${CMAKE_CURRENT_LIST_DIR}/../scripts/CopyRuntimeDlls.cmake"
	ABSOLUTE
)

# Copies the runtime libraries of a target next to its executable.
#
# Every executable owns its runtime directory, so two targets never write the
# same destination. The copy is performed by a script that retries a failed
# attempt, because anti-virus software and the Windows search indexer can hold
# a transient lock on a freshly written library.
#
# Set TRANSITIVE to also copy the transitive dependencies of the runtime
# libraries. The application needs them because its SDL3 libraries load
# FreeType, Brotli, and zlib at runtime.
function(reach_copy_runtime_dlls target_name)
	set(_options TRANSITIVE)
	cmake_parse_arguments(_reach "${_options}" "" "" ${ARGN})

	set(_transitive FALSE)
	if(_reach_TRANSITIVE)
		set(_transitive TRUE)
	endif()

	add_custom_command(TARGET "${target_name}" POST_BUILD
		COMMAND ${CMAKE_COMMAND}
			"-DDESTINATION=$<TARGET_FILE_DIR:${target_name}>"
			"-DFILES=$<TARGET_RUNTIME_DLLS:${target_name}>"
			"-DEXECUTABLE=$<TARGET_FILE:${target_name}>"
			"-DTRANSITIVE=${_transitive}"
			"-DVCPKG_EXECUTABLE=${Z_VCPKG_EXECUTABLE}"
			-P "${REACH_RUNTIME_COPY_SCRIPT}"
		VERBATIM
	)
endfunction()
