set(SCRIPTS_DIR "${CMAKE_CURRENT_SOURCE_DIR}/scripts")
set(ASSETS_DIR "${CMAKE_CURRENT_SOURCE_DIR}/assets")
set(IMAGES_DIR "${ASSETS_DIR}/images")
set(FONTS_DIR "${ASSETS_DIR}/fonts")

foreach(_dir IN ITEMS "${ASSETS_DIR}" "${IMAGES_DIR}" "${FONTS_DIR}" "${SCRIPTS_DIR}")
	if(NOT EXISTS "${_dir}")
		message(FATAL_ERROR "Missing directory: ${_dir}")
	endif()
endforeach()

foreach(_py_in IN ITEMS
	"${SCRIPTS_DIR}/provide-fonts.py.in"
	"${SCRIPTS_DIR}/gen-atlas-data.py.in"
	"${SCRIPTS_DIR}/gen-font-maps.py.in"
)
	if(NOT EXISTS "${_py_in}")
		message(FATAL_ERROR "Missing script template: ${_py_in}")
	endif()
	get_filename_component(_py_name "${_py_in}" NAME_WE)
	configure_file(
		"${_py_in}"
		"${CMAKE_BINARY_DIR}/scripts/${_py_name}.py"
		@ONLY
		NEWLINE_STYLE LF
	)
endforeach()

add_executable(reach
	"${CMAKE_CURRENT_SOURCE_DIR}/src/main.cpp"
	"${CMAKE_CURRENT_SOURCE_DIR}/src/drivers/bluetooth_driver.cpp"
	"${CMAKE_CURRENT_SOURCE_DIR}/src/drivers/speaker_driver.cpp"
	"${CMAKE_CURRENT_SOURCE_DIR}/src/drivers/recorder_driver.cpp"
	"${CMAKE_CURRENT_SOURCE_DIR}/src/utils/atlas_texture.cpp"
	"${CMAKE_CURRENT_SOURCE_DIR}/src/utils/font_pool.cpp"
)

target_include_directories(reach
	PRIVATE
		"${CMAKE_CURRENT_SOURCE_DIR}/include"
		"${CMAKE_BINARY_DIR}/include"
)

target_link_libraries(reach
	PRIVATE
		SDL3::SDL3
		SDL3_ttf::SDL3_ttf
		SDL3_image::SDL3_image
		advapi32
		ole32
		uuid
		windowsapp
)

target_compile_definitions(reach
	PRIVATE
		WIN32_LEAN_AND_MEAN
		NOMINMAX
		APP_NAME="Reach"
		APP_TITLE="com.zuudevs.reach"
		APP_VERSION="${CMAKE_PROJECT_VERSION}"
		APP_HEIGHT=96
		WINDOW_WIDTH=480
		WINDOW_BAR_HEIGHT=48
)

if(CLANG_TIDY_EXE AND TARGET reach)
    set_target_properties(reach PROPERTIES
        CXX_CLANG_TIDY "${CLANG_TIDY_EXE}"
    )
endif()

if(CMAKE_CXX_COMPILER_ID MATCHES "Clang")
	if(CMAKE_CXX_COMPILER_TARGET MATCHES "^i686")
		# Clang does not advertise standard coroutine support for 32-bit
		# Microsoft targets because its implementation is incomplete. C++/WinRT
		# includes the standard coroutine types unconditionally, while Reach does
		# not use coroutine syntax, so expose the MSVC STL types it requires.
		target_compile_definitions(reach PRIVATE __cpp_lib_coroutine=201902L)

		set(_arch_release_flags -msse2 -mfpmath=sse)
	else()
		set(_arch_release_flags -march=x86-64-v3)
	endif()

	target_compile_options(reach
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

	if(WIN32)
		target_link_options(reach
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
					-Wl,/SUBSYSTEM:WINDOWS,/ENTRY:mainCRTStartup
				>
		)
	endif()
endif()

target_precompile_headers(reach
	PRIVATE
		<atomic>
		<cstddef>
		<cstdint>
		<functional>
		<memory>
		<mutex>
		<string>
		<string_view>
		<utility>
		<vector>
		<SDL3/SDL.h>
		<SDL3_ttf/SDL_ttf.h>
		<SDL3_image/SDL_image.h>
)

file(GLOB _image_files CONFIGURE_DEPENDS "${IMAGES_DIR}/*")

set(_gen_out_dir "${CMAKE_BINARY_DIR}/include/variables")
set(_atlas_hpp "${_gen_out_dir}/atlas_data.hpp")
set(_font_maps_hpp "${_gen_out_dir}/font_maps.hpp")

add_custom_command(
	OUTPUT "${_atlas_hpp}" "${_font_maps_hpp}"
	COMMAND ${Python3_EXECUTABLE} "${CMAKE_BINARY_DIR}/scripts/provide-fonts.py"
	COMMAND ${CMAKE_COMMAND} -E make_directory "${CMAKE_BINARY_DIR}/assets/fonts"
	COMMAND ${CMAKE_COMMAND} -E copy_directory_if_different
		"${FONTS_DIR}" "${CMAKE_BINARY_DIR}/assets/fonts"
	COMMAND ${CMAKE_COMMAND} -E copy_directory_if_different
		"${IMAGES_DIR}" "${CMAKE_BINARY_DIR}/assets/images"
	COMMAND ${CMAKE_COMMAND} -E make_directory "${_gen_out_dir}"
	COMMAND ${Python3_EXECUTABLE} "${CMAKE_BINARY_DIR}/scripts/gen-atlas-data.py"
	COMMAND ${Python3_EXECUTABLE} "${CMAKE_BINARY_DIR}/scripts/gen-font-maps.py"
	DEPENDS
		"${CMAKE_BINARY_DIR}/scripts/provide-fonts.py"
		"${CMAKE_BINARY_DIR}/scripts/gen-atlas-data.py"
		"${CMAKE_BINARY_DIR}/scripts/gen-font-maps.py"
		${_image_files}
	WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
	VERBATIM
)

add_custom_target(generate_asset_variables DEPENDS "${_atlas_hpp}" "${_font_maps_hpp}")
add_dependencies(reach generate_asset_variables)

if(WIN32)
	add_custom_command(TARGET reach POST_BUILD
		COMMAND ${CMAKE_COMMAND} -E copy_if_different
			$<TARGET_RUNTIME_DLLS:reach>
			$<TARGET_FILE_DIR:reach>
		COMMAND_EXPAND_LISTS
		VERBATIM
	)
endif()

include(GNUInstallDirs)

if(${ENABLE_COVERAGE} EQUAL FALSE)
	install(
		TARGETS reach
		RUNTIME DESTINATION "${CMAKE_INSTALL_BINDIR}"
	)

	if(DEFINED VCPKG_INSTALLED_DIR AND DEFINED VCPKG_TARGET_TRIPLET)
		set(_vcpkg_bin_dir "${VCPKG_INSTALLED_DIR}/${VCPKG_TARGET_TRIPLET}$<IF:$<CONFIG:Debug>,/debug,>/bin")
		install(
			DIRECTORY "${_vcpkg_bin_dir}/"
			DESTINATION "${CMAKE_INSTALL_BINDIR}"
			FILES_MATCHING PATTERN "*.dll"
		)
	endif()

	install(
		DIRECTORY "${FONTS_DIR}/"
		DESTINATION "assets/fonts"
	)

	install(
		DIRECTORY "${IMAGES_DIR}/"
		DESTINATION "assets/images"
	)
else()
	# coverage dist for coverage output
endif()