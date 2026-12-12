using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using Microsoft.Management.Infrastructure;
using Microsoft.Management.Infrastructure.Options;

public static class ServiceAssociations
{
    const string Namespace = "root/cimv2";
    const string Association = "Win32_DependentService";

    sealed class Results : IObserver<CimInstance>, IDisposable
    {
        readonly ManualResetEventSlim done = new ManualResetEventSlim();
        readonly List<CimInstance> copies = new List<CimInstance>();
        Exception failure;

        public void OnNext(CimInstance row)
        {
            // Shortened results are borrowed only during OnNext.
            copies.Add(new CimInstance(row));
        }
        public void OnError(Exception error) { failure = error; done.Set(); }
        public void OnCompleted() { done.Set(); }
        public void Read(IObservable<CimInstance> query)
        {
            using (query.Subscribe(this))
            {
                if (!done.Wait(TimeSpan.FromSeconds(30))) throw new TimeoutException();
                if (failure != null) throw failure;
            }
        }
        public void Read(IEnumerable<CimInstance> query)
        {
            foreach (var row in query) OnNext(row);
        }
        public void Check(string[] expected, bool references, bool keys)
        {
            GC.Collect(2, GCCollectionMode.Forced, true, true);
            var names = new List<string>();
            foreach (var row in copies)
            {
                if (references)
                {
                    using var dependent = (CimInstance)row.CimInstanceProperties["Dependent"].Value;
                    using var antecedent = (CimInstance)row.CimInstanceProperties["Antecedent"].Value;
                    if (!String.Equals(Name(dependent), "Winmgmt", StringComparison.OrdinalIgnoreCase))
                        throw new Exception("Wrong dependent service");
                    names.Add(Name(antecedent));
                }
                else
                {
                    var displayName = row.CimInstanceProperties["DisplayName"]?.Value;
                    if (keys != (displayName == null))
                        throw new Exception("Unexpected DisplayName selection for KeysOnly=" + keys);
                    names.Add(Name(row));
                }
            }
            if (!names.OrderBy(x => x, StringComparer.OrdinalIgnoreCase)
                .SequenceEqual(expected.OrderBy(x => x, StringComparer.OrdinalIgnoreCase), StringComparer.OrdinalIgnoreCase))
                throw new Exception("Incorrect directed service associations: " + String.Join(",", names));
        }
        public void Dispose()
        {
            foreach (var row in copies) row.Dispose();
            done.Dispose();
        }
    }

    static string Name(CimInstance row) => (string)row.CimInstanceProperties["Name"].Value;

    public static int Run(CimInstance service, string[] expected)
    {
        if (expected.Length == 0) throw new Exception("Expected at least one prerequisite");
        int count = 0;
        foreach (bool keys in new[]{ false, true })
        foreach (bool asyncMode in new[]{ false, true })
        {
            using var associated = new Results();
            using var references = new Results();
            using (var session = CimSession.Create(null))
            using (var options = new CimOperationOptions { KeysOnly = keys, ShortenLifetimeOfResults = true })
            using (var source = session.GetInstance(Namespace, service))
            {
                if (asyncMode)
                {
                    associated.Read(session.EnumerateAssociatedInstancesAsync(Namespace, source,
                        Association, "Win32_Service", "Dependent", "Antecedent", options));
                    references.Read(session.EnumerateReferencingInstancesAsync(Namespace, source,
                        Association, "Dependent", options));
                }
                else
                {
                    associated.Read(session.EnumerateAssociatedInstances(Namespace, source,
                        Association, "Win32_Service", "Dependent", "Antecedent", options));
                    references.Read(session.EnumerateReferencingInstances(Namespace, source,
                        Association, "Dependent", options));
                }
            }
            associated.Check(expected, false, keys);
            references.Check(expected, true, keys);
            count += 2;
        }
        return count;
    }
}
