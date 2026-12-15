include(GoogleTest)

add_test(
	NAME reach_unit_lint_script_tests
	COMMAND
		"${Python3_EXECUTABLE}"
		"${CMAKE_CURRENT_SOURCE_DIR}/lint_scripts_test.py"
)
set_tests_properties(reach_unit_lint_script_tests PROPERTIES
	LABELS "unit"
	TIMEOUT 60
)

add_test(
	NAME reach_unit_artifact_to_gdrive_tests
	COMMAND
		"${Python3_EXECUTABLE}"
		"${CMAKE_CURRENT_SOURCE_DIR}/artifact_to_gdrive_test.py"
)
set_tests_properties(reach_unit_artifact_to_gdrive_tests PROPERTIES
	LABELS "unit"
	TIMEOUT 60
)

add_test(
	NAME reach_unit_coverage_tools_tests
	COMMAND
		"${Python3_EXECUTABLE}"
		"${CMAKE_CURRENT_SOURCE_DIR}/coverage_tools_test.py"
)
set_tests_properties(reach_unit_coverage_tools_tests PROPERTIES
	LABELS "unit"
	TIMEOUT 60
)

add_test(
	NAME reach_unit_runtime_copy_tests
	COMMAND
		"${CMAKE_COMMAND}"
		-P "${CMAKE_CURRENT_SOURCE_DIR}/runtime_copy_test.cmake"
)
set_tests_properties(reach_unit_runtime_copy_tests PROPERTIES
	LABELS "unit"
	TIMEOUT 60
)

add_test(
	NAME reach_unit_benchmark_tools_tests
	COMMAND
		"${Python3_EXECUTABLE}"
		"${CMAKE_CURRENT_SOURCE_DIR}/benchmark_tools_test.py"
)
set_tests_properties(reach_unit_benchmark_tools_tests PROPERTIES
	LABELS "unit"
	TIMEOUT 120
)

add_test(
	NAME reach_unit_release_tools_tests
	COMMAND
		"${Python3_EXECUTABLE}"
		"${CMAKE_CURRENT_SOURCE_DIR}/release_tools_test.py"
)
set_tests_properties(reach_unit_release_tools_tests PROPERTIES
	LABELS "unit"
	TIMEOUT 60
)

function(reach_prepare_unit_test_runtime target)
	# Every unit test target gets its own runtime directory. The runtime DLLs
	# and the Clang AddressSanitizer runtime are copied next to the executable
	# after the link, and Ninja links these targets in parallel. Sharing one
	# directory makes several builds write the same file at once, which fails
	# on Windows with "Access is denied".
	set_target_properties("${target}" PROPERTIES
		RUNTIME_OUTPUT_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/${target}"
	)
	reach_copy_runtime_dlls("${target}")
endfunction()

add_executable(reach_unit_algo_tests algo_test.cpp)
target_include_directories(reach_unit_algo_tests
	PRIVATE
		"${CMAKE_SOURCE_DIR}/app/include"
		"${CMAKE_BINARY_DIR}/include"
)
target_compile_features(reach_unit_algo_tests PRIVATE cxx_std_23)
target_link_libraries(reach_unit_algo_tests
	PRIVATE
		GTest::gtest_main
		GTest::gtest
)
reach_prepare_unit_test_runtime(reach_unit_algo_tests)
reach_discover_unit_tests(reach_unit_algo_tests)

add_executable(reach_unit_color_hex_tests color_hex_test.cpp)
target_include_directories(reach_unit_color_hex_tests
	PRIVATE
		"${CMAKE_SOURCE_DIR}/app/include"
		"${CMAKE_BINARY_DIR}/include"
)
target_compile_features(reach_unit_color_hex_tests PRIVATE cxx_std_23)
target_link_libraries(reach_unit_color_hex_tests
	PRIVATE
		GTest::gtest_main
		GTest::gtest
)
reach_prepare_unit_test_runtime(reach_unit_color_hex_tests)
reach_discover_unit_tests(reach_unit_color_hex_tests)

add_executable(reach_unit_enum_operator_tests enum_operator_test.cpp)
target_include_directories(reach_unit_enum_operator_tests
	PRIVATE
		"${CMAKE_SOURCE_DIR}/app/include"
		"${CMAKE_BINARY_DIR}/include"
)
target_compile_features(reach_unit_enum_operator_tests PRIVATE cxx_std_23)
target_link_libraries(reach_unit_enum_operator_tests
	PRIVATE
		GTest::gtest_main
		GTest::gtest
)
reach_prepare_unit_test_runtime(reach_unit_enum_operator_tests)
reach_discover_unit_tests(reach_unit_enum_operator_tests)

add_executable(reach_unit_slider_tests slider_test.cpp)
target_include_directories(reach_unit_slider_tests
	PRIVATE
		"${CMAKE_SOURCE_DIR}/app/include"
		"${CMAKE_BINARY_DIR}/include"
)
target_compile_features(reach_unit_slider_tests PRIVATE cxx_std_23)
target_link_libraries(reach_unit_slider_tests
	PRIVATE
		GTest::gtest_main
		GTest::gtest
		SDL3::SDL3
)
reach_prepare_unit_test_runtime(reach_unit_slider_tests)
reach_discover_unit_tests(reach_unit_slider_tests)

add_executable(reach_unit_container_tests container_test.cpp)
target_include_directories(reach_unit_container_tests
	PRIVATE
		"${CMAKE_SOURCE_DIR}/app/include"
		"${CMAKE_BINARY_DIR}/include"
)
target_compile_features(reach_unit_container_tests PRIVATE cxx_std_23)
target_link_libraries(reach_unit_container_tests
	PRIVATE
		GTest::gtest_main
		GTest::gtest
		SDL3::SDL3
)
reach_prepare_unit_test_runtime(reach_unit_container_tests)
reach_discover_unit_tests(reach_unit_container_tests)

if(ENABLE_SANITIZERS)
	foreach(reach_unit_target IN ITEMS
		reach_unit_algo_tests
		reach_unit_color_hex_tests
		reach_unit_enum_operator_tests
		reach_unit_slider_tests
		reach_unit_container_tests
	)
		reach_enable_sanitizers("${reach_unit_target}")
	endforeach()
endif()

add_custom_target(reach_unit_tests)
add_dependencies(reach_unit_tests
	reach_unit_algo_tests
	reach_unit_color_hex_tests
	reach_unit_enum_operator_tests
	reach_unit_slider_tests
	reach_unit_container_tests
)
