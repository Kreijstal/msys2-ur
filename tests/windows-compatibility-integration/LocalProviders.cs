using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Diagnostics.Eventing.Reader;
using System.Linq;
using System.Management;
using System.ServiceProcess;

public static partial class CompatibilityIntegration
{
    static string[] CheckLocalProviders(List<string> checks)
    {
        using var service = new ServiceController("EventLog");
        using var metadata = new ManagementObject("Win32_Service.Name='EventLog'");
        metadata.Get();
        Require(service.Status == ServiceControllerStatus.Running &&
            service.Status.ToString() == (string)metadata["State"], "EventLog service running in SCM and WMI", checks);
        Require(service.DisplayName == (string)metadata["DisplayName"], "Service display name matches WMI", checks);
        uint pid = (uint)metadata["ProcessId"];
        Require(pid > 0, "Service has a process", checks);
        using var process = new ManagementObject($"Win32_Process.Handle='{pid}'");
        process.Get();
        using var perf = new ManagementObjectSearcher(
            $"SELECT IDProcess, Name, ThreadCount FROM Win32_PerfRawData_PerfProc_Process WHERE IDProcess={pid}");
        using var rows = perf.Get();
        using var row = rows.Cast<ManagementObject>().Single();
        Require((uint)row["IDProcess"] == pid && (uint)process["ProcessId"] == pid,
            "Raw performance and process providers agree on service PID", checks);
        Require((uint)row["ThreadCount"] > 0 && (uint)process["ThreadCount"] > 0,
            "Both WMI providers report active threads", checks);
        string instance = (string)row["Name"];
        using var counter = new PerformanceCounter("Process", "ID Process", instance, true);
        using var threads = new PerformanceCounter("Process", "Thread Count", instance, true);
        Require(counter.RawValue == pid, "PerformanceCounter instance matches service PID", checks);
        Require(threads.RawValue > 0, "Read live service thread count", checks);
        Require(counter.RawValue == pid, "Counter instance stayed on the service process", checks);

        // Query by record number so concurrent writes cannot change the comparison.
        var query = new EventLogQuery("System", PathType.LogName, "*") { ReverseDirection = true };
        using var reader = new EventLogReader(query);
        using var entry = reader.ReadEvent();
        Require(entry?.RecordId > 0 && entry.LogName == "System", "Read System event metadata", checks);
        using var wmi = new ManagementObject($"Win32_NTLogEvent.Logfile='System',RecordNumber={entry.RecordId.Value}");
        wmi.Get();
        Require((uint)wmi["RecordNumber"] == entry.RecordId.Value && (string)wmi["Logfile"] == entry.LogName,
            "WMI retrieved the same channel and record", checks);
        Require((ushort)wmi["EventCode"] == entry.Id, "WMI and EventLog agree on event ID", checks);
        var generated = ManagementDateTimeConverter.ToDateTime((string)wmi["TimeGenerated"]);
        Require(Math.Abs((generated - entry.TimeCreated.Value).TotalSeconds) < 1,
            "Event generation times agree at classic log precision", checks);
        using var resumed = new EventLogReader(new EventLogQuery("System", PathType.LogName,
            $"*[System[EventRecordID={entry.RecordId.Value}]]"));
        using var exact = resumed.ReadEvent();
        Require(exact?.RecordId == entry.RecordId && exact.Id == entry.Id &&
            exact.ProviderName == entry.ProviderName, "Exact event query matches reverse read", checks);
        using var extra = resumed.ReadEvent();
        Require(extra == null, "Record ID uniquely selects the event", checks);
        return new[] { "System.Management", "System.Diagnostics.EventLog",
            "System.Diagnostics.PerformanceCounter", "System.ServiceProcess.ServiceController" };
    }
}
