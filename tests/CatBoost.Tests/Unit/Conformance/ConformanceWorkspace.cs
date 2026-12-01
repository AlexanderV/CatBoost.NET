using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;
using AwesomeAssertions;
using CatBoost.Conformance;

namespace CatBoost.Tests.Unit.Conformance;

/// <summary>The exit code and the lines of one run of the command.</summary>
internal sealed record CommandRun(int ExitCode, string[] Output, string[] Error);

/// <summary>
/// A temporary repository root with copies of selected descriptions and golden fixtures, next to the
/// results and output directories of a run. Every distortion happens here; the working tree is only read.
/// </summary>
internal sealed class ConformanceWorkspace : IDisposable
{
    private const string Manifest = "manifest.json";

    private readonly string temporary = Directory.CreateTempSubdirectory("catboost-conformance-").FullName;

    public ConformanceWorkspace(params string[] cases)
    {
        Directory.CreateDirectory(Path.Combine(Root, "reference", "cases"));
        Directory.CreateDirectory(Path.Combine(Root, "tests", "TestData"));
        foreach (var name in cases)
        {
            CopyCase(name, name);
        }
    }

    public static string RepositoryRoot { get; } = FindRepositoryRoot();

    public string Root => Path.Combine(temporary, "root");

    public string Results => Path.Combine(temporary, "results");

    public string Out => Path.Combine(temporary, "out");

    public string DescriptionPath(string name) => Path.Combine(Root, "reference", "cases", name + ".json");

    public string FixtureDirectory(string name) => Path.Combine(Root, "tests", "TestData", name);

    public string FixtureFile(string name, string file) => Path.Combine(FixtureDirectory(name), file);

    public string ResultFile(string name, string file) => Path.Combine(Results, name, file);

    /// <summary>Copies a case of the repository, optionally under another case name.</summary>
    public void CopyCase(string source, string name)
    {
        File.Copy(Path.Combine(RepositoryRoot, "reference", "cases", source + ".json"), DescriptionPath(name));
        CopyFiles(Path.Combine(RepositoryRoot, "tests", "TestData", source), FixtureDirectory(name), null);
        if (source != name)
        {
            EditJson(FixtureFile(name, Manifest), manifest => manifest["case"] = name);
        }
    }

    /// <summary>Makes the results of cases from their fixtures, without the manifest.</summary>
    public void CreateResults(params string[] cases)
    {
        foreach (var name in cases)
        {
            CopyFiles(FixtureDirectory(name), Path.Combine(Results, name), Manifest);
        }
    }

    /// <summary>Records the new SHA-256 of a changed fixture file in the manifest of the temporary copy.</summary>
    public void Rehash(string name, string file)
    {
        var hash = Convert.ToHexStringLower(SHA256.HashData(File.ReadAllBytes(FixtureFile(name, file))));
        EditJson(FixtureFile(name, Manifest), manifest => manifest["outputs"]![file] = hash);
    }

    /// <summary>Runs the command over the temporary root with exactly these arguments.</summary>
    public CommandRun Run(params string[] arguments) => Run(Root, arguments);

    /// <summary>Runs the command with <c>--out</c> set to <see cref="Out"/>.</summary>
    public CommandRun RunToOut(params string[] arguments) => Run([.. arguments, "--out", Out]);

    /// <summary>Runs the command over <see cref="Results"/> with <c>--out</c> set to <see cref="Out"/>.</summary>
    public CommandRun Compare(params string[] cases) => RunToOut([.. cases, "--results", Results]);

    public static CommandRun Run(string repositoryRoot, IReadOnlyList<string> arguments)
    {
        using var output = new StringWriter();
        using var error = new StringWriter();
        var exitCode = ConformanceCommand.Run(arguments, repositoryRoot, output, error);
        return new CommandRun(exitCode, Lines(output), Lines(error));
    }

    public JsonObject ReadReport(string name) => ReadJson(Path.Combine(Out, name, "report.json"));

    public static JsonObject ReadJson(string path) => JsonNode.Parse(File.ReadAllText(path))!.AsObject();

    public static void EditJson(string path, Action<JsonObject> edit)
    {
        var json = ReadJson(path);
        edit(json);
        File.WriteAllText(path, json.ToJsonString());
    }

    /// <summary>Replaces the first occurrence of a text that follows an anchor; both must exist.</summary>
    public static void ReplaceAfter(string path, string anchor, string oldText, string newText) =>
        File.WriteAllText(path, Replaced(File.ReadAllText(path), anchor, oldText, newText));

    /// <summary>Changes one cell of a TSV file after checking the value that is there.</summary>
    public static void SetCell(string path, string column, int row, string oldValue, string newValue)
    {
        var lines = File.ReadAllText(path).Split('\n');
        var index = Array.IndexOf(lines[0].Split('\t'), column);
        var cells = lines[row + 1].Split('\t');
        cells[index].Should().Be(oldValue, "the distortion starts from the value of the reference");
        cells[index] = newValue;
        lines[row + 1] = string.Join('\t', cells);
        File.WriteAllText(path, string.Join('\n', lines));
    }

    /// <summary>
    /// Replaces a text in one record of a dump: the header, a split (iteration and depth) or an iteration.
    /// </summary>
    public static void EditDump(string path, string record, string anchor, string oldText, string newText)
    {
        var lines = ReadDump(path);
        var index = FindRecord(lines, record);
        lines[index] = Replaced(lines[index], anchor, oldText, newText);
        WriteDump(path, lines);
    }

    /// <summary>Changes the structure of one record of a dump; the numbers that stay keep their text.</summary>
    public static void EditDumpRecord(string path, string record, Action<JsonObject> edit)
    {
        var lines = ReadDump(path);
        var index = FindRecord(lines, record);
        var json = JsonNode.Parse(lines[index])!.AsObject();
        edit(json);
        lines[index] = json.ToJsonString();
        WriteDump(path, lines);
    }

    /// <summary>
    /// Writes the same content of a dump in another encoding, after the byte order mark of that encoding.
    /// </summary>
    public static void RecodeDump(string path, Encoding encoding)
    {
        string text;
        using (var reader = new StreamReader(new GZipStream(File.OpenRead(path), CompressionMode.Decompress)))
        {
            text = reader.ReadToEnd();
        }

        var preamble = encoding.GetPreamble();
        preamble.Should().NotBeEmpty("the encoding has a byte order mark");
        using var stream = new GZipStream(File.Create(path), CompressionLevel.Optimal);
        stream.Write(preamble);
        stream.Write(encoding.GetBytes(text));
    }

    public static void RemoveDumpRecord(string path, string record)
    {
        var lines = ReadDump(path);
        lines.RemoveAt(FindRecord(lines, record));
        WriteDump(path, lines);
    }

    /// <summary>The relative paths and SHA-256 of every file below a directory.</summary>
    public static string[] Snapshot(string directory) =>
        [.. Directory.EnumerateFiles(directory, "*", SearchOption.AllDirectories)
            .Select(file => Path.GetRelativePath(directory, file) + " " + Convert.ToHexStringLower(SHA256.HashData(File.ReadAllBytes(file))))
            .Order(StringComparer.Ordinal)];

    public void Dispose() => Directory.Delete(temporary, recursive: true);

    /// <summary>
    /// The prefix that identifies a dump record: <c>header</c>, <c>split:iteration:depth</c> or
    /// <c>iteration:number</c>, in the field order that the reference writes.
    /// </summary>
    private static int FindRecord(List<string> lines, string record)
    {
        var parts = record.Split(':');
        var prefix = parts[0] switch
        {
            "split" => $"{{\"record\":\"split\",\"iteration\":{parts[1]},\"depth\":{parts[2]},",
            "iteration" => $"{{\"record\":\"iteration\",\"iteration\":{parts[1]},",
            _ => "{\"record\":\"header\",",
        };
        var index = lines.FindIndex(line => line.StartsWith(prefix, StringComparison.Ordinal));
        index.Should().BeGreaterThanOrEqualTo(0, "the dump holds the record {0}", record);
        return index;
    }

    private static List<string> ReadDump(string path)
    {
        using var reader = new StreamReader(new GZipStream(File.OpenRead(path), CompressionMode.Decompress));
        return [.. reader.ReadToEnd().Split('\n', StringSplitOptions.RemoveEmptyEntries)];
    }

    private static void WriteDump(string path, List<string> lines)
    {
        using var stream = new GZipStream(File.Create(path), CompressionLevel.Optimal);
        stream.Write(Encoding.UTF8.GetBytes(string.Concat(lines.Select(line => line + "\n"))));
    }

    private static string Replaced(string text, string anchor, string oldText, string newText)
    {
        var start = text.IndexOf(anchor, StringComparison.Ordinal);
        start.Should().BeGreaterThanOrEqualTo(0, "the anchor {0} exists", anchor);
        var index = text.IndexOf(oldText, start + anchor.Length, StringComparison.Ordinal);
        index.Should().BeGreaterThanOrEqualTo(0, "the value {0} follows the anchor", oldText);
        return string.Concat(text.AsSpan(0, index), newText, text.AsSpan(index + oldText.Length));
    }

    private static string[] Lines(StringWriter writer) =>
        writer.ToString().ReplaceLineEndings("\n").Split('\n', StringSplitOptions.RemoveEmptyEntries);

    private static void CopyFiles(string source, string target, string? excluded)
    {
        Directory.CreateDirectory(target);
        foreach (var file in Directory.EnumerateFiles(source).Where(file => Path.GetFileName(file) != excluded))
        {
            File.Copy(file, Path.Combine(target, Path.GetFileName(file)));
        }
    }

    private static string FindRepositoryRoot()
    {
        var directory = new DirectoryInfo(AppContext.BaseDirectory);
        while (directory is not null && !File.Exists(Path.Combine(directory.FullName, "CatBoost.sln")))
        {
            directory = directory.Parent;
        }

        return directory?.FullName ?? throw new InvalidOperationException("CatBoost.sln was not found.");
    }
}
