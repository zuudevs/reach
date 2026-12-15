include_guard(GLOBAL)

# Applies the production optimization, architecture, and linker flags to a
# target. The Reach application and the benchmark executables compile the same
# production headers, so they must use the same flags; otherwise a benchmark
# result does not describe the shipped code.
#
# Set WINDOWS_SUBSYSTEM to link the target as a Windows GUI application with
# the Win32 entry point. Benchmark executables are console applications and
# leave it unset.
function(reach_apply_release_options target_name)
	set(_options WINDOWS_SUBSYSTEM)
	cmake_parse_arguments(_reach "${_options}" "" "" ${ARGN})

	if(NOT CMAKE_CXX_COMPILER_ID MATCHES "Clang")
		return()
	endif()

	if(CMAKE_CXX_COMPILER_TARGET MATCHES "^i686")
		# Clang does not advertise standard coroutine support for 32-bit
		# Microsoft targets because its implementation is incomplete. C++/WinRT
		# includes the standard coroutine types unconditionally, while Reach does
		# not use coroutine syntax, so expose the MSVC STL types it requires.
		target_compile_definitions("${target_name}" PRIVATE __cpp_lib_coroutine=201902L)

		set(_arch_release_flags -msse2 -mfpmath=sse)
	else()
		set(_arch_release_flags -march=x86-64-v3)
	endif()

	target_compile_options("${target_name}"
		PRIVATE
			-Wall
			-Wextra
			-Wpedantic
			-fno-rtti
			$<$<CONFIG:Debug>:
				-O0
				-g
				-gcodeview
			>
			$<$<CONFIG:RelWithDebInfo>:
				-O2
				-g
				-gcodeview
				-flto=thin
				-fno-math-errno
				-DNDEBUG
				${_arch_release_flags}
			>
			$<$<CONFIG:Release>:
				-O3
				-flto=thin
				-fno-math-errno
				-fmerge-all-constants
				-fomit-frame-pointer
				-DNDEBUG
				${_arch_release_flags}
			>
	)

	if(NOT WIN32)
		return()
	endif()

	target_link_options("${target_name}"
		PRIVATE
			-fuse-ld=lld
			-Wl,/INCREMENTAL:NO
			-Wl,/BREPRO
			$<$<CONFIG:Debug>:
				-Wl,/DEBUG:GHASH
			>
			$<$<CONFIG:RelWithDebInfo>:
				-Wl,/DEBUG:GHASH
				-Wl,/OPT:REF
				-Wl,/OPT:ICF
				-Wl,/lldltocache:${CMAKE_BINARY_DIR}/lto.cache
			>
			$<$<CONFIG:Release>:
				-Wl,/OPT:REF
				-Wl,/OPT:ICF
				-Wl,/lldltocache:${CMAKE_BINARY_DIR}/lto.cache
			>
	)

	if(_reach_WINDOWS_SUBSYSTEM)
		target_link_options("${target_name}"
			PRIVATE
				$<$<CONFIG:Release>:
					-Wl,/SUBSYSTEM:WINDOWS,/ENTRY:mainCRTStartup
				>
		)
	endif()
endfunction()
