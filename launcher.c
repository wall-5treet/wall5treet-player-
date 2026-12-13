/* Starts the bundled Python on wall5treet.py, passing file names through. */
#include <windows.h>
#include <wchar.h>
int WINAPI wWinMain(HINSTANCE h, HINSTANCE p, PWSTR args, int show) {
    static wchar_t dir[32768], cmd[65536];
    GetModuleFileNameW(NULL, dir, 32768);
    *wcsrchr(dir, L'\\') = 0;
    swprintf(cmd, 65536, L"\"%ls\\runtime\\pythonw.exe\" -I -B \"%ls\\wall5treet.py\" %ls", dir, dir, args);
    STARTUPINFOW si = { sizeof si };
    PROCESS_INFORMATION pi;
    if (!CreateProcessW(NULL, cmd, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) {
        MessageBoxW(NULL, L"Wall5Treet Player could not start. Please reinstall it.", L"Wall5Treet Player", MB_ICONERROR);
        return 1;
    }
    AllowSetForegroundWindow(pi.dwProcessId);
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    return 0;
}
