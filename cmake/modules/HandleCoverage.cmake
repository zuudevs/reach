include_guard(GLOBAL)

function(reach_enable_coverage target_name)
	if(NOT CMAKE_CXX_COMPILER_ID MATCHES "Clang")
		message(FATAL_ERROR "Reach source coverage requires Clang")
	endif()

	target_compile_options("${target_name}"
		PRIVATE
			-fprofile-instr-generate
			-fcoverage-mapping
	)

	target_link_options("${target_name}"
		PRIVATE
			-fprofile-instr-generate
	)
endfunction()

function(reach_discover_unit_tests target_name)
	if(ENABLE_COVERAGE)
		reach_enable_coverage("${target_name}")
		set(_coverage_raw_dir
			"${CMAKE_SOURCE_DIR}/dist/${REACH_PRESET_NAME}/coverage/raw"
		)
		gtest_discover_tests("${target_name}"
			PROPERTIES
				LABELS unit
				ENVIRONMENT "LLVM_PROFILE_FILE=${_coverage_raw_dir}/%p-%m.profraw"
			DISCOVERY_MODE PRE_TEST
		)
	else()
		gtest_discover_tests("${target_name}"
			PROPERTIES
				LABELS unit
			DISCOVERY_MODE PRE_TEST
		)
	endif()
endfunction()

function(reach_add_coverage_test_report_target)
	set(_coverage_output_dir
		"${CMAKE_SOURCE_DIR}/dist/${REACH_PRESET_NAME}/coverage"
	)
	set(_coverage_raw_dir "${_coverage_output_dir}/raw")
	set(_coverage_profdata
		"${CMAKE_BINARY_DIR}/coverage/coverage.profdata"
	)
	get_filename_component(_coverage_llvm_tools_dir
		"${CMAKE_CXX_COMPILER}"
		DIRECTORY
	)
	set(_coverage_llvm_cov_command
		"${_coverage_llvm_tools_dir}/llvm-cov.exe"
	)
	set(_coverage_llvm_profdata_command
		"${_coverage_llvm_tools_dir}/llvm-profdata.exe"
	)
	foreach(_coverage_llvm_tool IN ITEMS
		"${_coverage_llvm_cov_command}"
		"${_coverage_llvm_profdata_command}"
	)
		if(NOT EXISTS "${_coverage_llvm_tool}")
			message(FATAL_ERROR
				"Reach source coverage requires the matching LLVM tool: "
				"${_coverage_llvm_tool}"
			)
		endif()
	endforeach()

	add_custom_target(coverage-test-report
		COMMAND
			"${Python3_EXECUTABLE}"
			"${CMAKE_SOURCE_DIR}/lint/run_coverage_report.py"
			--ctest-command "${CMAKE_CTEST_COMMAND}"
			--llvm-cov-command "${_coverage_llvm_cov_command}"
			--llvm-profdata-command "${_coverage_llvm_profdata_command}"
			--test-dir "${CMAKE_BINARY_DIR}"
			--label "unit"
			--source-dir "${CMAKE_SOURCE_DIR}"
			--binary "$<TARGET_FILE:reach>"
			--object "$<TARGET_FILE:reach_unit_algo_tests>"
			--object "$<TARGET_FILE:reach_unit_color_hex_tests>"
			--object "$<TARGET_FILE:reach_unit_enum_operator_tests>"
			--object "$<TARGET_FILE:reach_unit_slider_tests>"
			--object "$<TARGET_FILE:reach_unit_container_tests>"
			--raw-dir "${_coverage_raw_dir}"
			--profdata "${_coverage_profdata}"
			--junit "${_coverage_output_dir}/ctest-junit.xml"
			--output "${_coverage_output_dir}/coverage-report.json"
			--lcov "${_coverage_output_dir}/coverage.lcov"
			--schema "${CMAKE_SOURCE_DIR}/specs/v1/coverage.schema.json"
			--contract
				"${CMAKE_SOURCE_DIR}/specs/v1/contracts/coverage-foundation.json"
			--preset "${REACH_PRESET_NAME}"
			--architecture "${REACH_ARCHITECTURE}"
			--compiler "${REACH_COMPILER}"
		WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
		COMMENT
			"Running unit tests and validating the source coverage report"
		VERBATIM
	)

	add_dependencies(coverage-test-report
		reach
		reach_unit_tests
	)
endfunction()
