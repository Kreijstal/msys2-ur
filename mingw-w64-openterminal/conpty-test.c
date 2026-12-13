#include <windows.h>
#include <conpty.h>

int main(void)
{
    HANDLE in, writer, reader, out;
    HPCON console;
    if (!CreatePipe(&in, &writer, NULL, 0) || !CreatePipe(&reader, &out, NULL, 0))
        return 1;
    HRESULT hr = ConptyCreatePseudoConsole((COORD){80, 25}, in, out, 0, &console);
    CloseHandle(in);
    CloseHandle(out);
    if (FAILED(hr))
        return 2;
    hr = ConptyResizePseudoConsole(console, (COORD){100, 30});
    ConptyClosePseudoConsole(console);
    CloseHandle(writer);
    CloseHandle(reader);
    return FAILED(hr) ? 3 : 0;
}
