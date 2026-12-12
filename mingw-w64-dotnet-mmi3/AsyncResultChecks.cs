// Exercise the four asynchronous result proxies using the native sync peer.
using System;
using System.Runtime.InteropServices;
using Microsoft.Management.Infrastructure;
using Microsoft.Management.Infrastructure.Internal;
using Microsoft.Management.Infrastructure.Internal.Operations;
using Microsoft.Management.Infrastructure.Native;

static class AsyncResultChecks
{
    [DllImport("sync-results-driver")] static extern IntPtr reset_driver(uint mode);
    [DllImport("sync-results-driver")] static extern IntPtr callback_source(uint kind);
    [DllImport("sync-results-driver")] static extern uint driver_count(uint counter, uint kind);

    sealed class Observer : IObserver<object>
    {
        internal readonly Exception Failure = new Exception("observer failed");
        internal bool Throw;
        internal IDisposable Item;
        public void OnNext(object item)
        {
            Item = (IDisposable)item;
            if (Throw) throw Failure;
        }
        public void OnCompleted() => throw new Exception("Unexpected completion");
        public void OnError(Exception error) => throw error;
    }

    static void Check(int kind, bool shorten, string mode, bool baseline)
    {
        reset_driver(0);
        uint source = kind == 1 ? 1u : 0u;
        var observer = new Observer { Throw = mode == "throw" };
        CimAsyncCallbacksReceiverBase proxy = kind switch
        {
            0 => new CimAsyncInstanceObserverProxy(observer, Guid.Empty, "local", shorten),
            1 => new CimAsyncClassObserverProxy(observer, shorten),
            2 => new CimAsyncIndicationObserverProxy(observer, shorten),
            _ => new CimAsyncMethodResultObserverProxy(observer, Guid.Empty, "local", shorten)
        };
        var context = new CimOperationCallbackProcessingContext(proxy);
        if (mode == "suppressed")
            proxy.CallIntoUserCallback(context, () => {}, suppressFurtherUserCallbacks: true);
        using var instance = source == 0 ? MI_Instance.NewFromDirectPtr(callback_source(source)) : null;
        using var cls = source == 1 ? MI_Class.NewFromDirectPtr(callback_source(source)) : null;
        const MI_Result ok = MI_Result.MI_RESULT_OK;
        try
        {
            switch (proxy)
            {
                case CimAsyncInstanceObserverProxy i: i.InstanceResultCallback(context, null, instance, true, ok, null, null); break;
                case CimAsyncClassObserverProxy c: c.ClassCallback(context, null, cls, true, ok, null, null); break;
                case CimAsyncIndicationObserverProxy s: s.IndicationResultCallback(context, null, instance, "bookmark", "machine", true, ok, null, null); break;
                case CimAsyncMethodResultObserverProxy m: m.InstanceResultCallback(context, null, instance, true, ok, null, null); break;
            }
            if (observer.Throw) throw new Exception("Observer failure lost");
        }
        catch (Exception e) when (ReferenceEquals(e, observer.Failure)) {}
        if ((observer.Item == null) != (mode == "suppressed") || context.InUserCode)
            throw new Exception("Unexpected observer state");
        uint deleted = driver_count(2, source);
        bool retained = !shorten && mode == "success";
        Console.WriteLine($"kind={kind} shorten={shorten} mode={mode} deletes={deleted}");
        if (driver_count(1, source) != 1 || deleted != (retained || baseline ? 0u : 1u))
            throw new Exception("Incorrect clone lifetime");
        observer.Item?.Dispose();
        if (baseline) { GC.Collect(); GC.WaitForPendingFinalizers(); }
        if (driver_count(0, source) != 0 || driver_count(2, source) != 1)
            throw new Exception("Source deleted or clone cleanup failed");
    }

    static void Main(string[] args)
    {
        bool baseline = Array.IndexOf(args, "--baseline") >= 0;
        for (int kind = 0; kind < 4; kind++)
            foreach (bool shorten in new[] { false, true })
                foreach (string mode in new[] { "success", "suppressed", "throw" })
                    if (!baseline || (!shorten && mode != "success"))
                        Check(kind, shorten, mode, baseline);
        Console.WriteLine(baseline ? "REPRODUCED deferred async cleanup" : "PASS 24 async result lifetime cases");
    }
}
