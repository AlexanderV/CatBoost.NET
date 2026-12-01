using System.IO.Compression;
using System.Text;
using System.Text.Json;

namespace CatBoost.Conformance;

/// <summary>One record of a training dump, identified by its kind, iteration and depth.</summary>
internal sealed record DumpRecord(string Kind, int? Iteration, int? Depth, JsonElement Value)
{
    public const string Header = "header";
    public const string Split = "split";
    public const string IterationState = "iteration";

    public string Name => Kind switch
    {
        Split => $"split[iteration={Iteration},depth={Depth}]",
        IterationState => $"iteration[{Iteration}]",
        _ => Header,
    };

    public Position Position => Kind switch
    {
        Split => new Position(Stage.Split, Iteration, Depth),
        IterationState => new Position(Stage.Tree, Iteration),
        _ => new Position(Stage.Preprocessing),
    };

    private Rule RuleAt(IReadOnlyList<Segment> path) => Kind switch
    {
        Split => ArtifactRules.DumpSplit(path, Iteration!.Value, Depth!.Value),
        IterationState => ArtifactRules.DumpIteration(path, Iteration!.Value),
        _ => ArtifactRules.DumpHeader(path),
    };

    /// <summary>The comparer of the fields of this record.</summary>
    public JsonComparer Comparer(List<Divergence> divergences) =>
        new(divergences, Artifacts.Dump, Name, RuleAt)
        {
            NamedStrings = true,
            IsEmbeddedJson = path => Kind == Header && path is [{ Key: "params" }],
        };
}

/// <summary>Reads and compares dumps of format 1 (reference/README.md).</summary>
internal static class Dump
{
    private static readonly UTF8Encoding Utf8 = new(false, true);

    /// <summary>The records of a gzip compressed dump.</summary>
    /// <exception cref="InvalidDataException">The content is not a dump.</exception>
    public static IReadOnlyList<DumpRecord> Read(byte[] content)
    {
        using var compressed = new GZipStream(new MemoryStream(content), CompressionMode.Decompress);
        using var bytes = new MemoryStream();
        compressed.CopyTo(bytes);
        // Unlike a StreamReader, GetString keeps a byte order mark and detects no other encoding.
        var text = Utf8.GetString(bytes.ToArray());
        if (!text.EndsWith('\n'))
        {
            throw new InvalidDataException("the dump is empty or cut inside a line");
        }

        var records = text[..^1].Split('\n').Select(Record).ToList();
        if (records.Select(record => record.Name).Distinct(StringComparer.Ordinal).Count() != records.Count)
        {
            throw new InvalidDataException("the dump repeats a record");
        }

        return records;
    }

    public static void Compare(
        List<Divergence> divergences,
        IReadOnlyList<DumpRecord> expected,
        IReadOnlyList<DumpRecord> actual)
    {
        var others = actual.ToDictionary(record => record.Name, StringComparer.Ordinal);
        var names = expected.Select(record => record.Name).ToHashSet(StringComparer.Ordinal);
        foreach (var record in expected)
        {
            if (others.TryGetValue(record.Name, out var other))
            {
                record.Comparer(divergences).Compare(record.Value, other.Value);
            }
            else
            {
                Add(divergences, record, record.Name, Divergence.Present, Divergence.Absent);
            }
        }

        foreach (var record in actual.Where(record => !names.Contains(record.Name)))
        {
            Add(divergences, record, record.Name, Divergence.Absent, Divergence.Present);
        }

        // Records of both dumps must also come in the same order.
        var common = actual.Where(record => names.Contains(record.Name));
        var moved = expected.Where(record => others.ContainsKey(record.Name))
            .Zip(common)
            .FirstOrDefault(pair => pair.First.Name != pair.Second.Name);
        if (moved.First is not null)
        {
            Add(divergences, moved.First, "record order", moved.First.Name, moved.Second.Name);
        }
    }

    private static void Add(
        List<Divergence> divergences,
        DumpRecord record,
        string path,
        string expected,
        string actual) =>
        divergences.Add(new Divergence(record.Position, Artifacts.Dump, path, expected, actual));

    private static DumpRecord Record(string line)
    {
        var value = JsonValues.Parse(line);
        var kind = value.ValueKind == JsonValueKind.Object && value.TryGetProperty("record", out var name)
            && name.ValueKind == JsonValueKind.String
            ? name.GetString()
            : null;
        return kind switch
        {
            DumpRecord.Header => new DumpRecord(kind, null, null, value),
            DumpRecord.Split => new DumpRecord(kind, Number(value, "iteration"), Number(value, "depth"), value),
            DumpRecord.IterationState => new DumpRecord(kind, Number(value, "iteration"), null, value),
            _ => throw new InvalidDataException("the dump has a line that is not a record of a known kind"),
        };
    }

    private static int Number(JsonElement record, string field) =>
        record.TryGetProperty(field, out var value) && value.ValueKind == JsonValueKind.Number
            && value.TryGetInt32(out var number)
            ? number
            : throw new InvalidDataException($"a record of the dump has no integer '{field}'");
}
