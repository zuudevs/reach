#include <windows.h>

#include <filesystem>
#include <iostream>
#include <string>
#include <vector>

namespace {

constexpr DWORD kLoadLibrarySearchDllLoadDir  = 0x00000100;
constexpr DWORD kLoadLibrarySearchDefaultDirs = 0x00001000;

HMODULE loadModule(const std::filesystem::path &module_path) {
    return LoadLibraryExW(
        module_path.c_str(),
        nullptr,
        kLoadLibrarySearchDllLoadDir | kLoadLibrarySearchDefaultDirs
    );
}

} // namespace

int wmain(int argc, wchar_t *argv[]) {
    if (argc != 2) {
        std::cerr << "Usage: reach_install_dependency_probe <bin-directory>\n";
        return 2;
    }

    const std::filesystem::path bin_dir{argv[1]};
    std::error_code error;
    std::vector<std::filesystem::path> libraries;
    for (const auto &entry :
         std::filesystem::directory_iterator(bin_dir, error)) {
        if (entry.is_regular_file(error) &&
            entry.path().extension() == L".dll") {
            libraries.push_back(entry.path());
        }
    }
    if (error) {
        std::cerr << "Unable to enumerate installed DLLs: " << error.message()
                  << '\n';
        return 1;
    }

    const std::filesystem::path executable = bin_dir / "reach.exe";
    const HMODULE executable_module        = loadModule(executable);
    if (executable_module == nullptr) {
        const DWORD error_code = GetLastError();
        std::cerr
            << "Unable to load installed executable reach.exe (Win32 error "
            << error_code << ")\n";
        return 1;
    }
    FreeLibrary(executable_module);

    for (const auto &library : libraries) {
        const HMODULE module = loadModule(library);
        if (module == nullptr) {
            const DWORD error_code = GetLastError();
            std::cerr << "Unable to load installed runtime DLL "
                      << library.filename().string() << " (Win32 error "
                      << error_code << ")\n";
            return 1;
        }
        FreeLibrary(module);
    }

    std::cout << "Loaded reach.exe and " << libraries.size()
              << " installed runtime DLLs successfully.\n";
    return 0;
}
