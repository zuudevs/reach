include_guard(GLOBAL)

function(reach_add_benchmark_test_report_target)
	set(_benchmark_output_dir
		"${CMAKE_SOURCE_DIR}/dist/${REACH_PRESET_NAME}/benchmark"
	)
	set(_benchmark_raw_output
		"${_benchmark_output_dir}/benchmark-raw.json"
	)

	add_custom_target(benchmark-test-report
		COMMAND
			"${Python3_EXECUTABLE}"
			"${CMAKE_SOURCE_DIR}/lint/run_benchmark_report.py"
			--benchmark-command
				"$<TARGET_FILE:reach_container_layout_benchmark>"
			--output "${_benchmark_output_dir}/benchmark-report.json"
			--raw-output "${_benchmark_raw_output}"
			--schema "${CMAKE_SOURCE_DIR}/specs/v1/benchmark.schema.json"
			--telemetry-schema
				"${CMAKE_SOURCE_DIR}/specs/v1/host-telemetry.schema.json"
			--contract
				"${CMAKE_SOURCE_DIR}/specs/v1/contracts/container-layout.json"
			--preset "${REACH_PRESET_NAME}"
			--architecture "${REACH_ARCHITECTURE}"
			--compiler "${REACH_COMPILER}"
			--repetitions "10"
			--min-time-seconds "0.5"
			--warmup-time-seconds "0.5"
		WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
		COMMENT
			"Running the container layout benchmark and validating the benchmark report"
		VERBATIM
	)

	add_dependencies(benchmark-test-report
		reach_container_layout_benchmark
	)
endfunction()
