set(SCRIPTS_DIR "${CMAKE_CURRENT_SOURCE_DIR}/scripts")
set(ASSETS_DIR "${CMAKE_CURRENT_SOURCE_DIR}/assets")
set(IMAGES_DIR "${ASSETS_DIR}/images")
set(FONTS_DIR "${ASSETS_DIR}/fonts")

if(NOT EXISTS "${ASSETS_DIR}")
	message(FATAL_ERROR "Not existing directory ${ASSETS_DIR}.")

	if(NOT EXISTS "${IMAGES_DIR}")
		message(FATAL_ERROR "Not existing directory ${IMAGES_DIR}.")
	endif()
	if(NOT EXISTS "${FONTS_DIR}")
		message(FATAL_ERROR "Not existing directory ${IMAGES_DIR}.")
	endif()
endif()
if(NOT EXISTS "${SCRIPTS_DIR}")
	message(FATAL_ERROR "Not existing directory ${ASSETS_DIR}.")

	if(NOT EXISTS "${SCRIPTS_DIR}/gen-atlas-data.py.in")
		message(FATAL_ERROR "Not existing directory ${ASSETS_DIR}.")
	endif()
endif()

configure_file(
	"${CMAKE_CURRENT_SOURCE_DIR}/scripts/gen-atlas-data.py.in"
	"${CMAKE_BINARY_DIR}/scripts/gen-atlas-data.py"
	@ONLY
	NEWLINE_STYLE LF
)

configure_file(
	"${CMAKE_CURRENT_SOURCE_DIR}/scripts/gen-font-maps.py.in"
	"${CMAKE_BINARY_DIR}/scripts/gen-font-maps.py"
	@ONLY
	NEWLINE_STYLE LF
)

add_executable(reach
	"${CMAKE_CURRENT_SOURCE_DIR}/src/main.cpp"
	"${CMAKE_CURRENT_SOURCE_DIR}/src/drivers/bluetooth_driver.cpp"
	"${CMAKE_CURRENT_SOURCE_DIR}/src/drivers/speaker_driver.cpp"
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
		ole32
		uuid
		windowsapp
)

target_compile_definitions(reach
	PRIVATE
		APP_NAME="Reach"
		APP_TITLE="com.zuudevs.reach"
		APP_VERSION="${CMAKE_PROJECT_VERSION}"
		APP_HEIGHT=96
		WINDOW_WIDTH=480
		WINDOW_BAR_HEIGHT=48
)

add_custom_target(
	generate_asset_variables
	COMMAND ${Python3_EXECUTABLE} "${CMAKE_CURRENT_SOURCE_DIR}/scripts/provide-assets.py"
	COMMAND ${CMAKE_COMMAND} -E copy_directory_if_different 
		"${FONTS_DIR}" "${CMAKE_BINARY_DIR}/assets/fonts"
	COMMAND ${CMAKE_COMMAND} -E copy_directory_if_different 
		"${IMAGES_DIR}" "${CMAKE_BINARY_DIR}/assets/images"
	COMMAND ${CMAKE_COMMAND} -E make_directory "${CMAKE_BINARY_DIR}/include"
	COMMAND ${Python3_EXECUTABLE} "${CMAKE_BINARY_DIR}/scripts/gen-atlas-data.py"
	COMMAND ${Python3_EXECUTABLE} "${CMAKE_BINARY_DIR}/scripts/gen-font-maps.py"
	BYPRODUCTS 
		"${CMAKE_BINARY_DIR}/include/variables/atlas_data.hpp"
		"${CMAKE_BINARY_DIR}/include/variables/font_maps.hpp"
	WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}
	VERBATIM
)

add_dependencies(reach generate_asset_variables)
add_dependencies(reach format)