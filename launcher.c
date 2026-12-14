/* Wall5Treet Player.exe: runs the player inside its own process, so Windows shows its own name and icon. */
#include <windows.h>
#include <shellapi.h>
#include <stdlib.h>
#include <wchar.h>
typedef int (*py_main)(int, wchar_t **);
static wchar_t dir[32768], path[65536], old[32768];

static int fail(void) {
    MessageBoxW(NULL, L"Wall5Treet Player could not start. Please reinstall it.", L"Wall5Treet Player", MB_ICONERROR);
    return 1;
}
int WINAPI wWinMain(HINSTANCE h, HINSTANCE p, PWSTR args, int show) {
    /* A windowed program has no console; give Python somewhere harmless to read and write. */
    DWORD ids[3] = {STD_INPUT_HANDLE, STD_OUTPUT_HANDLE, STD_ERROR_HANDLE};
    for (int i = 0; i < 3; i++) {
        HANDLE s = GetStdHandle(ids[i]);
        DWORD flags;
        if (!s || s == INVALID_HANDLE_VALUE || !GetHandleInformation(s, &flags) || GetFileType(s) == FILE_TYPE_UNKNOWN)
            SetStdHandle(ids[i], CreateFileW(L"NUL", GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, 0, NULL));
    }
    GetModuleFileNameW(NULL, dir, 32768);
    *wcsrchr(dir, L'\\') = 0;
    swprintf(path, 65536, L"%ls\\runtime", dir);
    SetEnvironmentVariableW(L"PYTHONHOME", path);
    SetEnvironmentVariableW(L"PYTHONPATH", NULL);
    SetEnvironmentVariableW(L"PYTHONSTARTUP", NULL);
    SetEnvironmentVariableW(L"PYTHONNOUSERSITE", L"1");
    SetEnvironmentVariableW(L"PYTHONDONTWRITEBYTECODE", L"1");
    swprintf(path, 65536, L"%ls\\runtime\\Library\\bin", dir);
    SetDllDirectoryW(path);
    GetEnvironmentVariableW(L"PATH", old, 32768);
    wcscat(path, L";"); wcscat(path, old);
    SetEnvironmentVariableW(L"PATH", path);
    swprintf(path, 65536, L"%ls\\runtime\\python312.dll", dir);
    HMODULE python = LoadLibraryExW(path, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    py_main run = python ? (py_main)GetProcAddress(python, "Py_Main") : NULL;
    if (!run) return fail();

    int argc, n = 0;
    wchar_t **argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    wchar_t **out = calloc(argc + 3, sizeof *out);
    static wchar_t script[32768];
    swprintf(script, 32768, L"%ls\\wall5treet.pyc", dir);
    out[n++] = argv[0]; out[n++] = L"-B"; out[n++] = script;
    for (int i = 1; i < argc; i++) out[n++] = argv[i];
    return run(n, out);
}
