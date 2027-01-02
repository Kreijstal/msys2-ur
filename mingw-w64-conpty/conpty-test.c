/* conpty-test DLL: run a program in a pseudo console and expect its output */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef HRESULT (WINAPI *create_fn)(COORD, HANDLE, HANDLE, DWORD, HPCON *);

static char output[65536];
static HANDLE reader;

static DWORD WINAPI read_output(void *unused)
{
    DWORD len = 0, n;
    while (len < sizeof output - 1 && ReadFile(reader, output + len, sizeof output - 1 - len, &n, NULL) && n)
        len += n;
    return 0;
}

int main(int argc, char **argv)
{
    HMODULE dll = LoadLibraryA(argv[1]);
    create_fn create = dll ? (create_fn)(void *)GetProcAddress(dll, "ConptyCreatePseudoConsole") : NULL;
    HANDLE in, writer, out;
    HPCON console;
    if (!create || !CreatePipe(&in, &writer, NULL, 0) || !CreatePipe(&reader, &out, NULL, 0))
        return 1;
    if (FAILED(create((COORD){80, 25}, in, out, 0, &console)))
        return 2;
    CreateThread(NULL, 0, read_output, NULL, 0, NULL);

    STARTUPINFOEXA si = {.StartupInfo = {.cb = sizeof si, .dwFlags = STARTF_USESTDHANDLES}};
    PROCESS_INFORMATION pi;
    SIZE_T size = 0;
    char command[] = "cmd.exe /c echo conpty-works";
    InitializeProcThreadAttributeList(NULL, 1, 0, &size);
    si.lpAttributeList = malloc(size);
    InitializeProcThreadAttributeList(si.lpAttributeList, 1, 0, &size);
    UpdateProcThreadAttribute(si.lpAttributeList, 0, PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE, console, sizeof console, NULL, NULL);
    if (!CreateProcessA(NULL, command, NULL, NULL, FALSE, EXTENDED_STARTUPINFO_PRESENT, NULL, NULL, &si.StartupInfo, &pi))
        return 3;

    DWORD code = 1;
    WaitForSingleObject(pi.hProcess, 10000);
    GetExitCodeProcess(pi.hProcess, &code);
    for (int i = 0; i < 50 && !strstr(output, "conpty-works"); i++)
        Sleep(100);
    int ok = code == 0 && strstr(output, "conpty-works");
    printf("exit code %lx, output %s\n", code, ok ? "ok" : "missing");
    fflush(stdout);
    _exit(ok ? 0 : 4);
}
