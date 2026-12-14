function(reach_add_test_report_target target_name label output_subdirectory gate)
	set(_report_dir "${CMAKE_SOURCE_DIR}/dist/${REACH_PRESET_NAME}/${output_subdirectory}")
	set(_junit_path "${_report_dir}/ctest-junit.xml")
	set(_json_path "${_report_dir}/test-report.json")
	set(_label_args)
	if(NOT label STREQUAL "all")
		list(APPEND _label_args --label "${label}")
	endif()

	add_custom_target("${target_name}"
		COMMAND
			"${Python3_EXECUTABLE}"
			"${CMAKE_SOURCE_DIR}/lint/run_test_report.py"
			--ctest-command "${CMAKE_CTEST_COMMAND}"
			--test-dir "${CMAKE_BINARY_DIR}"
			${_label_args}
			--junit "${_junit_path}"
			--output "${_json_path}"
			--schema "${CMAKE_SOURCE_DIR}/specs/v1/test.schema.json"
			--contract "${REACH_TEST_CONTRACT}"
			--contract-id "${REACH_TEST_CONTRACT_ID}"
			--gate "${gate}"
			--preset "${REACH_PRESET_NAME}"
			--architecture "${REACH_ARCHITECTURE}"
			--compiler "${REACH_COMPILER}"
		WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
		COMMENT "Running ${label} tests and validating the test report"
		VERBATIM
	)
endfunction()

reach_add_test_report_target(unit-test-report unit test-results unit)
reach_add_test_report_target(integration-test-report integration test-results integration)
if(ENABLE_SANITIZERS)
	reach_add_test_report_target(sanitizer-test-report all sanitizer sanitizer)
endif()
reach_add_test_report_target(test-report all test-results all)
