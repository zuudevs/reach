find_program(RUN_CLANG_TIDY_SCRIPT NAMES "run-clang-tidy" "run-clang-tidy.py")

if(RUN_CLANG_TIDY_SCRIPT)
    add_custom_target(tidy
        COMMAND ${Python3_EXECUTABLE} ${RUN_CLANG_TIDY_SCRIPT}
            -quiet
            -p ${CMAKE_BINARY_DIR}
            -config-file ${CMAKE_SOURCE_DIR}/.clang-tidy
            ".*[/\\\\]app[/\\\\]src[/\\\\].*"
        COMMAND ${Python3_EXECUTABLE} ${RUN_CLANG_TIDY_SCRIPT}
            -quiet
            -p ${CMAKE_BINARY_DIR}
            -config-file ${CMAKE_SOURCE_DIR}/.clang-tidy
            -warnings-as-errors=*
            "-header-filter=.*[/\\\\]tests[/\\\\].*"
            ".*[/\\\\]tests[/\\\\].*"
        WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}
        COMMENT "Running clang-tidy in parallel"
        VERBATIM
    )

    add_custom_target(tidy-fix
        COMMAND ${Python3_EXECUTABLE} ${RUN_CLANG_TIDY_SCRIPT}
            -quiet
            -p ${CMAKE_BINARY_DIR}
            -config-file ${CMAKE_SOURCE_DIR}/.clang-tidy
            -fix
            ".*[/\\\\](app[/\\\\]src|tests)[/\\\\].*"
        WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}
        COMMENT "Running clang-tidy with auto-fix"
        VERBATIM
    )

    # The benchmark sources are new code, so they are held to the same strict
    # standard as the test sources. The target only exists in the presets that
    # build the measurement executables.
    if(REACH_BUILD_BENCHMARKS)
        add_custom_target(tidy-benchmark
            COMMAND ${Python3_EXECUTABLE} ${RUN_CLANG_TIDY_SCRIPT}
                -quiet
                -p ${CMAKE_BINARY_DIR}
                -config-file ${CMAKE_SOURCE_DIR}/.clang-tidy
                -warnings-as-errors=*
                "-header-filter=.*[/\\\\]benchmarks[/\\\\].*"
                ".*[/\\\\]benchmarks[/\\\\].*"
            WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}
            COMMENT "Running clang-tidy over the benchmark sources"
            VERBATIM
        )

        add_dependencies(tidy tidy-benchmark)
    endif()
endif()