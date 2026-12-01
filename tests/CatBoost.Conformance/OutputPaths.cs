namespace CatBoost.Conformance;

/// <summary>Keeps every write of the command away from the golden fixtures, reference/ and the inputs.</summary>
internal static class OutputPaths
{
    private const int MostLinks = 40;

    public const string Results = "results";
    public const string Report = "report.json";

    /// <exception cref="InvalidDataException">The command would write where it must not.</exception>
    public static void Check(string repositoryRoot, string output, string? results, IEnumerable<string> cases)
    {
        string[] protectedDirectories =
        [
            Resolve(Path.Combine(repositoryRoot, "tests", "TestData")),
            Resolve(Path.Combine(repositoryRoot, "reference")),
        ];
        var targets = cases
            .SelectMany(name => new[] { Path.Combine(output, name, Results), Path.Combine(output, name, Report) })
            .Prepend(output)
            .Select(path => Resolve(path))
            .ToList();
        // Inside such a directory, or a target that is removed together with it.
        var violated = Array.Find(
            protectedDirectories,
            directory => targets.Exists(target => IsWithin(target, directory))
                || targets.Skip(1).Any(target => IsWithin(directory, target)));
        if (violated is not null)
        {
            throw new InvalidDataException($"--out must not lead into {violated}");
        }

        if (results is null)
        {
            return;
        }

        var input = Resolve(results);
        if (targets.Exists(target => IsWithin(target, input) || IsWithin(input, target)))
        {
            throw new InvalidDataException("--out and --results must not overlap");
        }
    }

    /// <summary>Case is ignored: it may be ignored by the file system, and refusing more is safe.</summary>
    private static bool IsWithin(string path, string directory) =>
        (path + Path.DirectorySeparatorChar).StartsWith(
            Path.TrimEndingDirectorySeparator(directory) + Path.DirectorySeparatorChar,
            StringComparison.OrdinalIgnoreCase);

    /// <summary>The full path with every symbolic link on the way replaced by its target.</summary>
    private static string Resolve(string path)
    {
        var full = Path.GetFullPath(path);
        var root = Path.GetPathRoot(full)!;
        var links = 0;
        return Path.TrimEndingDirectorySeparator(Walk(root, full[root.Length..], ref links));
    }

    /// <summary>
    /// Follows a relative path step by step, as the system does: ".." in the target of a link applies to
    /// the directory that was reached, not to the text before it.
    /// </summary>
    private static string Walk(string current, string relative, ref int links)
    {
        char[] separators = [Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar];
        foreach (var step in relative.Split(separators, StringSplitOptions.RemoveEmptyEntries))
        {
            if (step == ".")
            {
                continue;
            }

            if (step == "..")
            {
                current = Path.GetDirectoryName(current) ?? current;
                continue;
            }

            var next = Path.Combine(current, step);
            var target = new FileInfo(next).LinkTarget;
            if (target is null)
            {
                current = next;
                continue;
            }

            if (++links > MostLinks)
            {
                throw new InvalidDataException($"too many symbolic links at {next}");
            }

            var root = Path.GetPathRoot(target) ?? string.Empty;
            current = Walk(root.Length > 0 ? root : current, target[root.Length..], ref links);
        }

        return current;
    }
}
