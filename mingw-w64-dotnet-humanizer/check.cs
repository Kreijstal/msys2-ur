using System;
using System.Globalization;
using Humanizer;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.Versioning;
using System.Security.Cryptography;

static void Require(bool condition, string message)
{
    if (!condition) throw new Exception(message);
}
CultureInfo.CurrentCulture = CultureInfo.GetCultureInfo("en-US");
CultureInfo.CurrentUICulture = CultureInfo.GetCultureInfo("en-US");
Require("SomePropertyName".Underscore() == "some_property_name", "Snake-case conversion failed");
Require("person".Pluralize() == "people", "Irregular pluralization failed");
Require("people".Singularize() == "person", "Singularization failed");
Require("SomePropertyName".Humanize() == "Some property name", "Humanized label incorrect");
Require(42.ToWords() == "forty-two", "Number formatting failed");
Require(TimeSpan.FromMinutes(2).Humanize() == "2 minutes", "Embedded neutral resources missing");
var assembly = typeof(StringHumanizeExtensions).Assembly;
var identity = assembly.GetName();
Require(assembly.GetCustomAttribute<TargetFrameworkAttribute>()?.FrameworkName == ".NETCoreApp,Version=v8.0",
    "Expected the .NET 8 implementation");
using var archive = ZipFile.OpenRead(args[0]);
using var packed = archive.GetEntry("lib/net8.0/Humanizer.dll").Open();
using var loaded = File.OpenRead(assembly.Location);
Require(SHA256.HashData(packed).AsSpan().SequenceEqual(SHA256.HashData(loaded)),
    "Loaded Humanizer differs from the freshly packed DLL");
Require(identity.Version == new Version(2, 14, 0, 0), "Incorrect assembly version");
Require(Convert.ToHexString(identity.GetPublicKeyToken()) == "979442B78DFC278E", "Incorrect signing identity");
Console.WriteLine("PASS: Humanizer casing, inflection, words, resources and signing identity");
