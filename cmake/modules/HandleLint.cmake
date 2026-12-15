set(_reach_lint_dir "${CMAKE_SOURCE_DIR}/lint")
set(_reach_test_schema "${CMAKE_SOURCE_DIR}/specs/v1/test.schema.json")
set(_reach_test_contract "${CMAKE_SOURCE_DIR}/specs/v1/contracts/test-foundation.json")
set(_reach_coverage_schema "${CMAKE_SOURCE_DIR}/specs/v1/coverage.schema.json")
set(_reach_coverage_comparison_schema
	"${CMAKE_SOURCE_DIR}/specs/v1/coverage-comparison.schema.json"
)
set(_reach_coverage_contract
	"${CMAKE_SOURCE_DIR}/specs/v1/contracts/coverage-foundation.json"
)
set(_reach_benchmark_schema "${CMAKE_SOURCE_DIR}/specs/v1/benchmark.schema.json")
set(_reach_benchmark_comparison_schema
	"${CMAKE_SOURCE_DIR}/specs/v1/benchmark-comparison.schema.json"
)
set(_reach_telemetry_schema
	"${CMAKE_SOURCE_DIR}/specs/v1/host-telemetry.schema.json"
)
set(_reach_benchmark_contract
	"${CMAKE_SOURCE_DIR}/specs/v1/contracts/container-layout.json"
)

add_custom_target(lint-version
	COMMAND
		"${Python3_EXECUTABLE}"
		"${_reach_lint_dir}/check_version.py"
		--root "${CMAKE_SOURCE_DIR}"
	WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
	COMMENT "Checking that every project version source agrees"
	VERBATIM
)

add_custom_target(lint-structure
	COMMAND
		"${Python3_EXECUTABLE}"
		"${_reach_lint_dir}/check_structure.py"
		--root "${CMAKE_SOURCE_DIR}"
	WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
	COMMENT "Checking repository ownership boundaries"
	VERBATIM
)

add_custom_target(lint-schema
	COMMAND
		"${Python3_EXECUTABLE}"
		"${_reach_lint_dir}/validate_artifacts.py"
		--schema "${_reach_test_schema}"
	WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
	COMMENT "Validating the test result schema"
	VERBATIM
)

add_custom_target(lint-contract
	COMMAND
		"${Python3_EXECUTABLE}"
		"${_reach_lint_dir}/validate_test_contract.py"
		--contract "${_reach_test_contract}"
	WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
	COMMENT "Validating the test measurement contract"
	VERBATIM
)

add_custom_target(lint-coverage-schema
	COMMAND
		"${Python3_EXECUTABLE}"
		"${_reach_lint_dir}/validate_artifacts.py"
		--schema "${_reach_coverage_schema}"
	WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
	COMMENT "Validating the coverage result schema"
	VERBATIM
)

add_custom_target(lint-coverage-contract
	COMMAND
		"${Python3_EXECUTABLE}"
		"${_reach_lint_dir}/validate_coverage_contract.py"
		--contract "${_reach_coverage_contract}"
	WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
	COMMENT "Validating the coverage measurement contract"
	VERBATIM
)

add_custom_target(lint-coverage-comparison-schema
	COMMAND
		"${Python3_EXECUTABLE}"
		"${_reach_lint_dir}/validate_artifacts.py"
		--schema "${_reach_coverage_comparison_schema}"
	WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
	COMMENT "Validating the coverage comparison result schema"
	VERBATIM
)

add_custom_target(lint-links
	COMMAND
		"${Python3_EXECUTABLE}"
		"${_reach_lint_dir}/check_links.py"
		--root "${CMAKE_SOURCE_DIR}"
	WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
	COMMENT "Checking relative Markdown links"
	VERBATIM
)

add_custom_target(lint-benchmark-schema
	COMMAND
		"${Python3_EXECUTABLE}"
		"${_reach_lint_dir}/validate_artifacts.py"
		--schema "${_reach_benchmark_schema}"
	WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
	COMMENT "Validating the benchmark result schema"
	VERBATIM
)

add_custom_target(lint-benchmark-comparison-schema
	COMMAND
		"${Python3_EXECUTABLE}"
		"${_reach_lint_dir}/validate_artifacts.py"
		--schema "${_reach_benchmark_comparison_schema}"
	WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
	COMMENT "Validating the benchmark comparison result schema"
	VERBATIM
)

add_custom_target(lint-telemetry-schema
	COMMAND
		"${Python3_EXECUTABLE}"
		"${_reach_lint_dir}/validate_artifacts.py"
		--schema "${_reach_telemetry_schema}"
	WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
	COMMENT "Validating the host telemetry schema"
	VERBATIM
)

add_custom_target(lint-benchmark-contract
	COMMAND
		"${Python3_EXECUTABLE}"
		"${_reach_lint_dir}/validate_benchmark_contract.py"
		--contract "${_reach_benchmark_contract}"
	WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
	COMMENT "Validating the benchmark measurement contract"
	VERBATIM
)

add_custom_target(lint-artifacts
	COMMAND
		"${Python3_EXECUTABLE}"
		"${_reach_lint_dir}/check_artifacts.py"
		--root "${CMAKE_SOURCE_DIR}"
	WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
	COMMENT "Checking report output directories for binaries"
	VERBATIM
)

add_custom_target(lint
	DEPENDS
		lint-version
		lint-structure
		lint-schema
		lint-contract
		lint-coverage-schema
		lint-coverage-contract
		lint-coverage-comparison-schema
		lint-benchmark-schema
		lint-benchmark-comparison-schema
		lint-telemetry-schema
		lint-benchmark-contract
		lint-links
		lint-artifacts
)
