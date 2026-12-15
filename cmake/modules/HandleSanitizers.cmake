include_guard(GLOBAL)

include("${CMAKE_SOURCE_DIR}/cmake/modules/HandleRuntimeCopy.cmake")

function(reach_enable_sanitizers target_name)
	if(NOT CMAKE_CXX_COMPILER_ID MATCHES "Clang")
		message(FATAL_ERROR "Reach sanitizers require Clang")
	endif()

	if(NOT DEFINED REACH_ASAN_RUNTIME_DLL)
		execute_process(
			COMMAND "${CMAKE_CXX_COMPILER}" -print-runtime-dir
			OUTPUT_VARIABLE _reach_clang_runtime_dir
			OUTPUT_STRIP_TRAILING_WHITESPACE
			RESULT_VARIABLE _reach_clang_runtime_result
		)

		if(NOT _reach_clang_runtime_result EQUAL 0)
			message(FATAL_ERROR "Unable to locate the Clang sanitizer runtime")
		endif()

		get_filename_component(
			_reach_clang_runtime_parent
			"${_reach_clang_runtime_dir}"
			DIRECTORY
		)
		file(GLOB _reach_asan_runtime_dlls
			"${_reach_clang_runtime_parent}/windows/clang_rt.asan_dynamic-*.dll"
		)
		list(LENGTH _reach_asan_runtime_dlls _reach_asan_runtime_count)

		if(NOT _reach_asan_runtime_count EQUAL 1)
			message(FATAL_ERROR
				"Expected one Clang AddressSanitizer runtime DLL, found "
				"${_reach_asan_runtime_count}"
			)
		endif()

		list(GET _reach_asan_runtime_dlls 0 _reach_asan_runtime_dll)
		set(REACH_ASAN_RUNTIME_DLL "${_reach_asan_runtime_dll}" CACHE INTERNAL
			"Clang AddressSanitizer runtime DLL"
		)
	endif()

	target_compile_options("${target_name}"
		PRIVATE
			-fsanitize=address,undefined
			-fno-sanitize-recover=all
			-fno-omit-frame-pointer
	)

	target_link_options("${target_name}"
		PRIVATE
			-fsanitize=address,undefined
	)

	add_custom_command(TARGET "${target_name}" POST_BUILD
		COMMAND "${CMAKE_COMMAND}"
			"-DDESTINATION=$<TARGET_FILE_DIR:${target_name}>"
			"-DFILES=${REACH_ASAN_RUNTIME_DLL}"
			-P "${REACH_RUNTIME_COPY_SCRIPT}"
		COMMENT "Copying the Clang AddressSanitizer runtime"
		VERBATIM
	)
endfunction()
