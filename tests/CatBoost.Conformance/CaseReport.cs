using System.Runtime.InteropServices;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace CatBoost.Conformance;

/// <summary>Writes the raw results and the report of a case under the output directory.</summary>
internal static class CaseReport
{
    private const int MostDivergences = 100;

    private static readonly JsonSerializerOptions Options = new()
    {
        WriteIndented = true,
        NewLine = "\n",
        Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
    };

    public static void Write(
        string directory,
        Fixture fixture,
        IReadOnlyDictionary<string, byte[]?> results,
        string resultsSource,
        CaseComparison comparison)
    {
        // What an earlier run left is removed first, so a link in its place is not written through.
        var raw = Path.Combine(directory, OutputPaths.Results);
        var report = Path.Combine(directory, OutputPaths.Report);
        Directory.CreateDirectory(directory);
        if (Directory.Exists(raw))
        {
            Directory.Delete(raw, recursive: true);
        }

        File.Delete(report);
        Directory.CreateDirectory(raw);
        foreach (var (name, content) in results)
        {
            if (name.EndsWith('/'))
            {
                Directory.CreateDirectory(Path.Combine(raw, name));
            }
            else if (content is not null)
            {
                File.WriteAllBytes(Path.Combine(raw, name), content);
            }
        }

        File.WriteAllText(report, Build(fixture, resultsSource, comparison).ToJsonString(Options) + "\n");
    }

    private static JsonObject Build(Fixture fixture, string resultsSource, CaseComparison comparison)
    {
        var description = fixture.Description.Value;
        var manifest = fixture.Manifest;
        var parameters = new JsonObject();
        foreach (var field in (string[])
            ["dataset", "operation", "parameters", "seed", "backend", "threads", "expected"])
        {
            parameters[field] = Copy(description.GetProperty(field));
        }

        var divergences = comparison.Divergences.Take(MostDivergences).Select(Entry).ToArray<JsonNode>();
        return new JsonObject
        {
            ["case"] = fixture.Description.Name,
            ["status"] = comparison.Passed ? "passed" : "failed",
            ["comparison_type"] = description.GetProperty("comparison_policy").GetString(),
            ["relative_tolerance"] = Ad22.RelativeTolerance,
            ["atol"] = 0,
            ["reference_sha"] = manifest.GetProperty("reference").GetProperty("sha").GetString(),
            ["reference"] = Copy(manifest.GetProperty("reference")),
            ["environment"] = new JsonObject
            {
                ["reference"] = Copy(manifest.GetProperty("environment")),
                ["conformance"] = new JsonObject
                {
                    ["os"] = RuntimeInformation.OSDescription,
                    ["architecture"] = RuntimeInformation.ProcessArchitecture.ToString(),
                    ["runtime"] = RuntimeInformation.FrameworkDescription,
                },
            },
            ["parameters"] = parameters,
            ["results_source"] = resultsSource,
            ["exception_candidate"] = comparison.ExceptionCandidate,
            ["divergence_count"] = comparison.Divergences.Count,
            ["first_divergence"] = comparison.Passed ? null : Entry(comparison.Divergences[0]),
            ["divergences"] = new JsonArray(divergences),
        };
    }

    /// <summary>The name of a stage as the report and the output lines write it.</summary>
    public static string Name(Stage stage) => JsonNamingPolicy.SnakeCaseLower.ConvertName(stage.ToString());

    private static JsonObject Entry(Divergence divergence) => new()
    {
        ["stage"] = Name(divergence.Position.Stage),
        ["iteration"] = divergence.Position.Iteration,
        ["file"] = divergence.File,
        ["path"] = divergence.Path,
        ["expected"] = divergence.Expected,
        ["actual"] = divergence.Actual,
        // JSON has no infinity: an error that overflows is written as the largest number.
        ["absolute_error"] = Finite(divergence.Error?.Absolute),
        ["relative_error"] = Finite(divergence.Error?.Relative),
        ["ulp_error"] = divergence.Error?.Ulp,
    };

    private static double? Finite(double? value) => value is { } number ? Math.Min(number, double.MaxValue) : null;

    private static JsonNode? Copy(JsonElement element) => JsonNode.Parse(element.GetRawText());
}
