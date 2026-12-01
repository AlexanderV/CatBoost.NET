using System.Security.Cryptography;
using System.Text.Json;

namespace CatBoost.Conformance;

/// <summary>The golden fixtures of a case, verified against their manifest. They are only read.</summary>
internal sealed class Fixture
{
    // Manifest fields that repeat the description.
    private static readonly string[] SameAsDescription =
        ["operation", "backend", "threads", "seed", "parameters", "expected", "comparison_policy"];

    private Fixture(CaseDescription description, JsonElement manifest, Dictionary<string, byte[]> files)
    {
        Description = description;
        Manifest = manifest;
        Files = files;
    }

    public CaseDescription Description { get; }

    public JsonElement Manifest { get; }

    /// <summary>The content of every file the manifest lists, by name.</summary>
    public IReadOnlyDictionary<string, byte[]> Files { get; }

    /// <exception cref="InvalidDataException">The fixtures are missing or do not match.</exception>
    public static Fixture Load(CaseDescription description, string directory)
    {
        var name = description.Name;
        var manifestPath = Path.Combine(directory, Artifacts.Manifest);
        if (!File.Exists(manifestPath))
        {
            throw new InvalidDataException($"{name}: no fixtures: {manifestPath} was not found");
        }

        try
        {
            var manifest = JsonValues.Parse(File.ReadAllText(manifestPath));
            CheckDescription(description, manifest);
            return new Fixture(description, manifest, ReadOutputs(description, directory, manifest));
        }
        catch (Exception error) when (error is JsonException or InvalidDataException or IOException
            or InvalidOperationException or KeyNotFoundException)
        {
            throw new InvalidDataException($"{name}: fixtures: {error.Message}", error);
        }
    }

    private static void CheckDescription(CaseDescription description, JsonElement manifest)
    {
        var value = description.Value;
        var dataset = value.GetProperty("dataset");
        var expected = SameAsDescription.Select(field => (field, value.GetProperty(field)))
            .Append(("dataset", dataset.GetProperty("name")))
            .Append(("inputs", dataset.GetProperty("files")));
        foreach (var (field, content) in expected)
        {
            if (!JsonElement.DeepEquals(manifest.GetProperty(field), content))
            {
                throw new InvalidDataException($"'{field}' of the manifest differs from the description");
            }
        }

        if (manifest.GetProperty("case").GetString() != description.Name)
        {
            throw new InvalidDataException("'case' of the manifest is another case");
        }

        // The report records both.
        if (manifest.GetProperty("reference").GetProperty("sha").ValueKind != JsonValueKind.String
            || manifest.GetProperty("environment").ValueKind != JsonValueKind.Object)
        {
            throw new InvalidDataException("the manifest does not name the reference and its environment");
        }
    }

    private static Dictionary<string, byte[]> ReadOutputs(
        CaseDescription description,
        string directory,
        JsonElement manifest)
    {
        var files = new Dictionary<string, byte[]>(StringComparer.Ordinal);
        foreach (var output in manifest.GetProperty("outputs").EnumerateObject())
        {
            if (output.Name != Path.GetFileName(output.Name))
            {
                throw new InvalidDataException($"output '{output.Name}' of the manifest is not a file name");
            }

            var path = Path.Combine(directory, output.Name);
            if (!File.Exists(path))
            {
                throw new InvalidDataException($"{output.Name} of the manifest was not found");
            }

            var content = File.ReadAllBytes(path);
            var hash = Convert.ToHexStringLower(SHA256.HashData(content));
            if (hash != output.Value.GetString())
            {
                throw new InvalidDataException(
                    $"{output.Name}: SHA-256 is {hash}, the manifest says {output.Value.GetString()}");
            }

            files.Add(output.Name, content);
        }

        var unlisted = Directory.EnumerateFileSystemEntries(directory)
            .Select(Path.GetFileName)
            .FirstOrDefault(entry => entry != Artifacts.Manifest && !files.ContainsKey(entry!));
        if (unlisted is not null)
        {
            throw new InvalidDataException($"{unlisted} is not listed in the manifest");
        }

        CheckOutputs(description, files);
        return files;
    }

    /// <summary>A manifest that lists too little would make a comparison without data pass.</summary>
    private static void CheckOutputs(CaseDescription description, Dictionary<string, byte[]> files)
    {
        string[] required = description.ExpectsError
            ? [Artifacts.Error]
            : [Artifacts.Model, Artifacts.Predictions, Artifacts.LeafIndexes];
        var missing = Array.Find(required, file => !files.ContainsKey(file));
        if (missing is not null)
        {
            throw new InvalidDataException($"the manifest lists no {missing}");
        }

        if (description.Dumps != files.ContainsKey(Artifacts.Dump))
        {
            throw new InvalidDataException($"'dump' of the description and {Artifacts.Dump} do not agree");
        }
    }
}
