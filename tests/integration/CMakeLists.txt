add_executable(reach_install_dependency_probe install_dependency_probe.cpp)
target_compile_features(reach_install_dependency_probe PRIVATE cxx_std_23)
target_compile_definitions(reach_install_dependency_probe PRIVATE
	WIN32_LEAN_AND_MEAN
	NOMINMAX
)

if(NOT ENABLE_COVERAGE)
	add_test(
		NAME reach_integration_install_smoke
		COMMAND
			"${Python3_EXECUTABLE}"
			"${CMAKE_CURRENT_SOURCE_DIR}/install_smoke_test.py"
			--source-dir "${CMAKE_SOURCE_DIR}"
			--binary-dir "${CMAKE_BINARY_DIR}"
			--install-dir "${CMAKE_SOURCE_DIR}/dist/${REACH_PRESET_NAME}"
			--cmake-command "${CMAKE_COMMAND}"
			--architecture "${REACH_ARCHITECTURE}"
			--dependency-probe "$<TARGET_FILE:reach_install_dependency_probe>"
	)

	set_tests_properties(reach_integration_install_smoke PROPERTIES
		LABELS "integration"
		TIMEOUT 180
	)
endif()

add_custom_target(reach_integration_tests)
add_dependencies(reach_integration_tests reach_install_dependency_probe)
