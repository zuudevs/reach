find_package(benchmark CONFIG REQUIRED)

add_executable(reach_container_layout_benchmark
	"${CMAKE_CURRENT_SOURCE_DIR}/container_layout_benchmark.cpp"
)

target_include_directories(reach_container_layout_benchmark
	PRIVATE
		"${CMAKE_SOURCE_DIR}/app/include"
)

target_compile_features(reach_container_layout_benchmark PRIVATE cxx_std_23)

target_link_libraries(reach_container_layout_benchmark
	PRIVATE
		benchmark::benchmark_main
		benchmark::benchmark
		SDL3::SDL3
)

# The benchmark compiles the same production headers as the application, so it
# must use the same optimization, architecture, and linker flags.
reach_apply_release_options(reach_container_layout_benchmark)

if(WIN32)
	reach_copy_runtime_dlls(reach_container_layout_benchmark)
endif()
