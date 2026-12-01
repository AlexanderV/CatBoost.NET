using System.Text;
using System.Text.Json;

namespace CatBoost.Conformance;

/// <summary>The outcome of one case: every divergence in the order of the stages.</summary>
internal sealed record CaseComparison(IReadOnlyList<Divergence> Divergences, bool ExceptionCandidate)
{
    public bool Passed => Divergences.Count == 0;
}

/// <summary>Compares the whole layout of the results of one case with its fixtures.</summary>
internal static class CaseComparer
{
    private static readonly UTF8Encoding Utf8 = new(false, true);

    /// <param name="fixture">The verified fixtures.</param>
    /// <param name="results">
    /// The result files by name; a directory has a name that ends with '/', and a file that cannot be
    /// read has no content.
    /// </param>
    public static CaseComparison Compare(Fixture fixture, IReadOnlyDictionary<string, byte[]?> results)
    {
        var divergences = new List<Divergence>();
        IReadOnlyList<DumpRecord>? expectedDump = null;
        IReadOnlyList<DumpRecord>? actualDump = null;

        var files = fixture.Files.Keys.Union(results.Keys, StringComparer.Ordinal)
            .OrderBy(Artifacts.Rank)
            .ThenBy(file => file, StringComparer.Ordinal);
        foreach (var file in files)
        {
            var isExpected = fixture.Files.TryGetValue(file, out var expected);
            var isActual = results.TryGetValue(file, out var actual);
            if (!isExpected || !isActual)
            {
                divergences.Add(new Divergence(
                    new Position(Artifacts.StageOfFile(file)),
                    file,
                    string.Empty,
                    isExpected ? Divergence.Present : Divergence.Absent,
                    isActual ? Divergence.Present : Divergence.Absent));
                continue;
            }

            if (actual is null)
            {
                divergences.Add(Unreadable(file));
            }
            else if (file == Artifacts.Dump)
            {
                expectedDump = ReadFixture(fixture, file, () => Dump.Read(expected!));
                var read = TryRead(divergences, file, () =>
                {
                    var records = Dump.Read(actual);
                    Dump.Compare(divergences, expectedDump, records);
                    return records;
                }, out actualDump);
                actualDump = read ? actualDump : null;
            }
            else
            {
                CompareFile(divergences, fixture, file, expected!, actual);
            }
        }

        // OrderBy is stable: equal positions keep the order of the files and of their content.
        var ordered = divergences
            .OrderBy(divergence => divergence.Position, Comparer<Position>.Create(Position.Compare))
            .ToList();
        var candidate = ordered.Count > 0 && expectedDump is not null && actualDump is not null
            && EquivalentChoice.Explains(expectedDump, actualDump, ordered);
        return new CaseComparison(ordered, candidate);
    }

    private static void CompareFile(
        List<Divergence> divergences,
        Fixture fixture,
        string file,
        byte[] expected,
        byte[] actual)
    {
        switch (file)
        {
            case Artifacts.Model:
                CompareJson(divergences, fixture, file, expected, actual, new JsonComparer(
                    divergences, file, string.Empty, ArtifactRules.Model)
                {
                    ModelShapes = true,
                    IsEmbeddedJson = path => path is [{ Key: "model_info" }, { Key: "training" }],
                });
                break;
            case Artifacts.Error:
                CompareJson(divergences, fixture, file, expected, actual, new JsonComparer(
                    divergences, file, string.Empty, ArtifactRules.Error));
                break;
            case Artifacts.LeafIndexes or Artifacts.Predictions:
                var table = ReadFixture(fixture, file, () => TsvComparer.Table.Parse(Utf8.GetString(expected)));
                TryRead(divergences, file, () =>
                {
                    var other = TsvComparer.Table.Parse(Utf8.GetString(actual));
                    TsvComparer.Compare(divergences, file, table, other);
                    return other;
                }, out _);

                break;
            default:
                // An unknown file is compared exactly.
                if (!expected.AsSpan().SequenceEqual(actual))
                {
                    divergences.Add(new Divergence(
                        new Position(Artifacts.StageOfFile(file)), file, string.Empty, "<same bytes>", "<other bytes>"));
                }

                break;
        }
    }

    private static void CompareJson(
        List<Divergence> divergences,
        Fixture fixture,
        string file,
        byte[] expected,
        byte[] actual,
        JsonComparer comparer)
    {
        var value = ReadFixture(fixture, file, () => ParseJson(expected));
        TryRead(divergences, file, () =>
        {
            var other = ParseJson(actual);
            comparer.Compare(value, other);
            return other;
        }, out _);
    }

    private static JsonElement ParseJson(byte[] content) => JsonValues.Parse(Utf8.GetString(content));

    /// <summary>A fixture that cannot be read makes the run impossible.</summary>
    private static T ReadFixture<T>(Fixture fixture, string file, Func<T> read)
    {
        try
        {
            return read();
        }
        catch (Exception error) when (IsUnreadable(error))
        {
            throw new InvalidDataException($"{fixture.Description.Name}: fixtures: {file}: {error.Message}", error);
        }
    }

    private static Divergence Unreadable(string file) => new(
        new Position(Artifacts.StageOfFile(file)), file, string.Empty, Divergence.Present, Divergence.Unreadable);

    /// <summary>
    /// A result file that cannot be read is a divergence. Some values only fail when they are compared,
    /// so the comparison of result content runs inside this as well.
    /// </summary>
    private static bool TryRead<T>(List<Divergence> divergences, string file, Func<T> read, out T? value)
    {
        try
        {
            value = read();
            return true;
        }
        catch (Exception error) when (IsUnreadable(error))
        {
            divergences.Add(Unreadable(file));
            value = default;
            return false;
        }
    }

    // A strict UTF-8 decoder reports bad bytes as an ArgumentException; System.Text.Json reports a lone
    // surrogate as an InvalidOperationException and a huge exponent as an ArgumentOutOfRangeException
    // or an OverflowException.
    private static bool IsUnreadable(Exception error) =>
        error is JsonException or InvalidDataException or ArgumentException or InvalidOperationException
            or OverflowException or FormatException;
}
