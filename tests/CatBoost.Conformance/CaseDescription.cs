using System.Text.Json;
using System.Text.RegularExpressions;

namespace CatBoost.Conformance;

/// <summary>
/// A test description of <c>reference/cases/</c>. The rules are those of reference/README.md, checked
/// here independently of the reference runner.
/// </summary>
internal sealed partial class CaseDescription
{
    private static readonly string[] Required =
        ["dataset", "operation", "parameters", "seed", "backend", "threads", "expected", "comparison_policy"];

    // Set only by their own description fields.
    private static readonly string[] FieldParameters =
        ["random_seed", "seed", "thread_count", "threads", "task_type", "backend"];

    // Parameters that name files.
    private static readonly string[] FileParameters =
        ["cd", "column_description", "model_format", "learn_group_weights", "test_group_weights", "init_model"];

    private static readonly string[] FileParameterSuffixes =
        ["_file", "_set", "_path", "_dir", "_pairs", "_baseline", "_graph", "_timestamps", "_log"];

    private CaseDescription(string name, JsonElement value)
    {
        Name = name;
        Value = value;
    }

    public string Name { get; }

    /// <summary>The whole validated description.</summary>
    public JsonElement Value { get; }

    public bool ExpectsError => Value.GetProperty("expected").GetProperty("outcome").GetString() == "error";

    public bool Dumps => Value.TryGetProperty("dump", out var dump) && dump.GetBoolean();

    public static bool IsName(string name) => CaseName().IsMatch(name);

    /// <exception cref="InvalidDataException">The description is not valid.</exception>
    public static CaseDescription Load(string name, string path)
    {
        try
        {
            Require(IsName(name), "the file name must be <case>.json with <case> of a-z, 0-9, '-' and '_'");
            var value = JsonValues.Parse(File.ReadAllText(path));
            Validate(value);
            return new CaseDescription(name, value);
        }
        catch (Exception error) when (error is JsonException or InvalidDataException or IOException)
        {
            throw new InvalidDataException($"{Path.GetFileName(path)}: {error.Message}", error);
        }
    }

    private static void Validate(JsonElement description)
    {
        RequireObject(description, "the description", Required, "dump");
        Require(IsText(description.GetProperty("operation"), "fit"), "unknown operation");
        Require(IsText(description.GetProperty("backend"), "cpu"), "unknown backend");
        Require(IsText(description.GetProperty("comparison_policy"), "ad22"), "unknown comparison_policy");
        Require(IsInteger(description.GetProperty("seed"), 0), "seed must be a non-negative integer");
        Require(IsInteger(description.GetProperty("threads"), 1), "threads must be a positive integer");
        var outcome = RequireObject(description.GetProperty("expected"), "expected", ["outcome"])
            .GetProperty("outcome");
        Require(IsText(outcome, "success") || IsText(outcome, "error"), "unknown expected.outcome");
        ValidateDataset(description.GetProperty("dataset"));
        var parameters = ValidateParameters(description.GetProperty("parameters"));

        if (!description.TryGetProperty("dump", out var dump))
        {
            return;
        }

        Require(dump.ValueKind is JsonValueKind.True or JsonValueKind.False, "dump must be true or false");
        if (dump.GetBoolean())
        {
            Require(IsText(outcome, "success"), "a dump needs expected.outcome success");
            Require(
                parameters.TryGetProperty("iterations", out var iterations) && IsInteger(iterations, 1),
                "a dump needs the integer parameter 'iterations' in parameters.fit");
        }
    }

    private static void ValidateDataset(JsonElement dataset)
    {
        RequireObject(dataset, "dataset", ["name", "files"]);
        var name = dataset.GetProperty("name");
        Require(
            name.ValueKind == JsonValueKind.String && name.GetString()!.Length > 0,
            "dataset.name must be a non-empty string");
        var files = RequireObject(dataset.GetProperty("files"), "dataset.files", ["learn", "test", "column_description"]);
        foreach (var role in files.EnumerateObject())
        {
            var where = $"dataset.files.{role.Name}";
            var entry = RequireObject(role.Value, where, ["path", "sha256"]);
            var path = entry.GetProperty("path");
            Require(
                path.ValueKind == JsonValueKind.String && path.GetString() is { Length: > 0 } text
                    && text[0] != '/' && !text.Split('/').Contains("..", StringComparer.Ordinal),
                $"{where}.path must be a relative path without '..'");
            var hash = entry.GetProperty("sha256");
            Require(
                hash.ValueKind == JsonValueKind.String && Sha256().IsMatch(hash.GetString()!),
                $"{where}.sha256 must be 64 lowercase hexadecimal digits");
        }
    }

    private static JsonElement ValidateParameters(JsonElement parameters)
    {
        RequireObject(parameters, "parameters", ["fit", "prediction_types"]);
        var fit = parameters.GetProperty("fit");
        Require(fit.ValueKind == JsonValueKind.Object, "parameters.fit must be an object");
        Require(
            fit.TryGetProperty("loss_function", out var loss) && loss.ValueKind == JsonValueKind.String,
            "missing field 'loss_function' in parameters.fit");
        foreach (var parameter in fit.EnumerateObject())
        {
            var name = parameter.Name;
            Require(ParameterName().IsMatch(name), $"invalid parameter name '{name}'");
            Require(
                !FieldParameters.Contains(name, StringComparer.Ordinal),
                $"parameter '{name}' is set only by the description fields seed, threads and backend");
            Require(
                !FileParameters.Contains(name, StringComparer.Ordinal)
                    && !Array.Exists(FileParameterSuffixes, suffix => name.EndsWith(suffix, StringComparison.Ordinal)),
                $"parameter '{name}' names a file; files are described only in dataset.files");
            Require(
                parameter.Value.ValueKind is JsonValueKind.String or JsonValueKind.Number,
                $"parameter '{name}' must be a string or a number");
        }

        var types = parameters.GetProperty("prediction_types");
        Require(
            types.ValueKind == JsonValueKind.Array
                && types.EnumerateArray().All(type => type.ValueKind == JsonValueKind.String)
                && types.EnumerateArray().Any(type => IsText(type, "RawFormulaVal")),
            "parameters.prediction_types must be a list of names that contains RawFormulaVal");
        return fit;
    }

    private static JsonElement RequireObject(
        JsonElement value,
        string where,
        string[] keys,
        params string[] optional)
    {
        Require(value.ValueKind == JsonValueKind.Object, $"{where} must be an object");
        foreach (var key in keys)
        {
            Require(value.TryGetProperty(key, out _), $"missing field '{key}' in {where}");
        }

        foreach (var name in value.EnumerateObject().Select(property => property.Name))
        {
            Require(
                keys.Contains(name, StringComparer.Ordinal) || optional.Contains(name, StringComparer.Ordinal),
                $"unknown field '{name}' in {where}");
        }

        return value;
    }

    private static bool IsText(JsonElement value, string text) =>
        value.ValueKind == JsonValueKind.String && value.GetString() == text;

    /// <summary>An integer literal: 1.0 and 1e0 are not integers, as in the reference runner.</summary>
    private static bool IsInteger(JsonElement value, long least) =>
        value.ValueKind == JsonValueKind.Number && value.TryGetInt64(out var number) && number >= least;

    private static void Require(bool condition, string message)
    {
        if (!condition)
        {
            throw new InvalidDataException(message);
        }
    }

    [GeneratedRegex(@"^[a-z0-9][a-z0-9_-]*\z")]
    private static partial Regex CaseName();

    [GeneratedRegex(@"^[a-z][a-z0-9_]*\z")]
    private static partial Regex ParameterName();

    [GeneratedRegex(@"^[0-9a-f]{64}\z")]
    private static partial Regex Sha256();
}
