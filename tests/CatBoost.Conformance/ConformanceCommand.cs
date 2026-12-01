using System.Text;

namespace CatBoost.Conformance;

/// <summary>
/// The conformance command: compares C# results with the golden fixtures of the reference by AD-22.
/// Arguments, exit codes, output and the report are described in the README.md of this project.
/// </summary>
public static class ConformanceCommand
{
    private const string ReferenceCopy = "reference_copy";

    /// <summary>A case with everything read and compared, ready to be written.</summary>
    private sealed record Outcome(
        Fixture Fixture,
        IReadOnlyDictionary<string, byte[]?> Results,
        string Source,
        CaseComparison Comparison);

    /// <summary>Runs the command: <c>[--results &lt;dir&gt;] [--out &lt;dir&gt;] [&lt;case&gt;...]</c>.</summary>
    /// <param name="arguments">The command line arguments.</param>
    /// <param name="repositoryRoot">
    /// The directory that holds <c>reference/cases/</c> and <c>tests/TestData/</c>.
    /// </param>
    /// <param name="output">Receives the lines of passed cases and the final success line.</param>
    /// <param name="error">Receives divergences and errors.</param>
    /// <returns>0 when every case passes, 1 on a divergence, 2 when the run cannot be done.</returns>
    public static int Run(IReadOnlyList<string> arguments, string repositoryRoot, TextWriter output, TextWriter error)
    {
        ArgumentNullException.ThrowIfNull(arguments);
        ArgumentException.ThrowIfNullOrEmpty(repositoryRoot);
        ArgumentNullException.ThrowIfNull(output);
        ArgumentNullException.ThrowIfNull(error);
        try
        {
            return Execute(CommandLine.Parse(arguments), Path.GetFullPath(repositoryRoot), output, error);
        }
        catch (Exception failure) when (failure is InvalidDataException or IOException
            or UnauthorizedAccessException or ArgumentException or NotSupportedException
            or InvalidOperationException)
        {
            error.WriteLine($"error: {failure.Message}");
            return 2;
        }
    }

    private static int Execute(CommandLine command, string root, TextWriter output, TextWriter error)
    {
        // Everything is checked and compared before the first write.
        var fixtures = Load(command, root);
        if (command.Results is not null && !Directory.Exists(command.Results))
        {
            throw new InvalidDataException($"--results is not a directory: {command.Results}");
        }

        var target = command.Output ?? Path.Combine(root, "artifacts", "conformance");
        OutputPaths.Check(root, target, command.Results, fixtures.Select(fixture => fixture.Description.Name));
        var outcomes = fixtures.Select(fixture => Compare(fixture, command.Results)).ToList();
        var unexpected = UnexpectedResults(command, outcomes);

        foreach (var outcome in outcomes)
        {
            CaseReport.Write(
                Path.Combine(target, outcome.Fixture.Description.Name),
                outcome.Fixture,
                outcome.Results,
                outcome.Source,
                outcome.Comparison);
        }

        foreach (var outcome in outcomes)
        {
            var name = outcome.Fixture.Description.Name;
            if (outcome.Comparison.Passed)
            {
                output.WriteLine($"{name}: passed");
            }
            else
            {
                error.WriteLine(Line(name, outcome.Comparison));
            }
        }

        foreach (var entry in unexpected)
        {
            error.WriteLine($"results: unexpected entry {entry}");
        }

        if (unexpected.Count > 0 || outcomes.Exists(outcome => !outcome.Comparison.Passed))
        {
            error.WriteLine("conformance: failed");
            return 1;
        }

        output.WriteLine("conformance: ok");
        return 0;
    }

    private static List<Fixture> Load(CommandLine command, string root)
    {
        var casesDirectory = Path.Combine(root, "reference", "cases");
        var data = Path.Combine(root, "tests", "TestData");
        if (!Directory.Exists(casesDirectory))
        {
            throw new InvalidDataException($"no descriptions: {casesDirectory} was not found");
        }

        var all = Directory.GetFiles(casesDirectory, "*.json")
            .Select(path => Path.GetFileNameWithoutExtension(path))
            .Order(StringComparer.Ordinal)
            .ToList();
        if (all.Count == 0)
        {
            throw new InvalidDataException($"no descriptions in {casesDirectory}");
        }

        var unknown = command.Cases.FirstOrDefault(name => !all.Contains(name, StringComparer.Ordinal));
        if (unknown is not null)
        {
            throw new InvalidDataException($"unknown case '{unknown}'");
        }

        // A run of all cases must not lose one with its description.
        if (command.Cases.Count == 0 && Directory.Exists(data))
        {
            var orphan = Directory.GetDirectories(data)
                .Select(path => Path.GetFileName(path))
                .FirstOrDefault(name => !all.Contains(name, StringComparer.Ordinal));
            if (orphan is not null)
            {
                throw new InvalidDataException($"fixtures without a description: {orphan}");
            }
        }

        return (command.Cases.Count > 0 ? command.Cases : all)
            .Select(name => CaseDescription.Load(name, Path.Combine(casesDirectory, name + ".json")))
            .Select(description => Fixture.Load(description, Path.Combine(data, description.Name)))
            .ToList();
    }

    private static Outcome Compare(Fixture fixture, string? results)
    {
        if (results is null)
        {
            // In S0 the results of C# are copies of the outputs of the reference.
            var copies = fixture.Files.ToDictionary(file => file.Key, file => (byte[]?)file.Value, StringComparer.Ordinal);
            return new Outcome(fixture, copies, ReferenceCopy, CaseComparer.Compare(fixture, copies));
        }

        var directory = Path.Combine(results, fixture.Description.Name);
        var files = new Dictionary<string, byte[]?>(StringComparer.Ordinal);
        if (Directory.Exists(directory))
        {
            foreach (var path in Directory.GetFiles(directory))
            {
                files.Add(Path.GetFileName(path), TryReadBytes(path));
            }

            // A directory is not part of the layout; its name alone is reported.
            foreach (var path in Directory.GetDirectories(directory))
            {
                files.Add(Path.GetFileName(path) + "/", []);
            }
        }

        return new Outcome(fixture, files, directory, CaseComparer.Compare(fixture, files));
    }

    /// <summary>The content of a result file, or <see langword="null"/> for a link to nowhere and the like.</summary>
    private static byte[]? TryReadBytes(string path)
    {
        try
        {
            return File.ReadAllBytes(path);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            return null;
        }
    }

    /// <summary>Entries of the results directory that no case reads, checked when all cases run.</summary>
    private static List<string> UnexpectedResults(CommandLine command, List<Outcome> outcomes)
    {
        if (command.Results is null || command.Cases.Count > 0)
        {
            return [];
        }

        var names = outcomes.Select(outcome => outcome.Fixture.Description.Name).ToHashSet(StringComparer.Ordinal);
        return Directory.EnumerateFileSystemEntries(command.Results)
            .Select(path => Path.GetFileName(path))
            .Where(name => !names.Contains(name) || !Directory.Exists(Path.Combine(command.Results, name)))
            .Order(StringComparer.Ordinal)
            .ToList();
    }

    private static string Line(string name, CaseComparison comparison)
    {
        var first = comparison.Divergences[0];
        var line = new StringBuilder($"{name}: failed at {CaseReport.Name(first.Position.Stage)}");
        if (first.Position.Iteration is { } iteration)
        {
            line.Append(", iteration ").Append(Invariant.Text(iteration));
        }

        line.Append(": ").Append(first.File).Append(' ').Append(first.Path).Append(": expected ").Append(first.Expected).Append(", actual ").Append(first.Actual);
        if (first.Error is { } numeric)
        {
            line.Append(", absolute error ").Append(Invariant.Text(numeric.Absolute))
                .Append(", relative error ").Append(Invariant.Text(numeric.Relative))
                .Append(", ulp error ").Append(Invariant.Text(numeric.Ulp));
        }

        if (comparison.ExceptionCandidate)
        {
            line.Append(" [exception_candidate]");
        }

        return line.ToString();
    }
}
