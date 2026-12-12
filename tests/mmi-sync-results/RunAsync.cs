using System;
using System.Reflection;
using System.Runtime.InteropServices;

public static class RunAsync
{
    public static void Check(string driver)
    {
        // Load the peer by absolute path in the fixture, independent of PSHOME.
        var fixture = typeof(AsyncResultChecks);
        var handle = NativeLibrary.Load(driver);
        NativeLibrary.SetDllImportResolver(fixture.Assembly, (name, _, _) =>
            name == "sync-results-driver" ? handle : IntPtr.Zero);
        var main = fixture.GetMethod("Main", BindingFlags.Static | BindingFlags.NonPublic);
        main.Invoke(null, new object[] { Array.Empty<string>() });
    }
}
